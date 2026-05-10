import time
import logging
from urllib.parse import quote

import httpx

logger = logging.getLogger(__name__)

WECOM_API_BASE = "https://qyapi.weixin.qq.com/cgi-bin"
WECOM_OAUTH_BASE = "https://open.weixin.qq.com/connect/oauth2"
WECOM_QRCONNECT_BASE = "https://open.work.weixin.qq.com/wwopen/sso"
TOKEN_REFRESH_THRESHOLD = 600


class WeComAPIError(Exception):
    def __init__(self, errcode: int, errmsg: str):
        self.errcode = errcode
        self.errmsg = errmsg
        super().__init__(f"[{errcode}] {errmsg}")


class TokenManager:
    def __init__(self, corpid: str, corpsecret: str):
        self._corpid = corpid
        self._corpsecret = corpsecret
        self._token: str | None = None
        self._expires_in: int = 0
        self._acquired_at: float = 0.0

    def get_valid_token(self) -> str:
        now = time.time()
        if self._token and (now - self._acquired_at) < (self._expires_in - TOKEN_REFRESH_THRESHOLD):
            return self._token
        return self._fetch_token()

    def _fetch_token(self) -> str:
        url = f"{WECOM_API_BASE}/gettoken"
        params = {"corpid": self._corpid, "corpsecret": self._corpsecret}
        resp = httpx.get(url, params=params)
        data = resp.json()
        if data.get("errcode", 0) != 0:
            raise WeComAPIError(data.get("errcode", -1), data.get("errmsg", "unknown"))
        self._token = data["access_token"]
        self._expires_in = data.get("expires_in", 7200)
        self._acquired_at = time.time()
        logger.info("WeCom token acquired, expires in %ss", self._expires_in)
        return self._token


class WeComClient:
    def __init__(self, corpid: str, agent_id: int, corpsecret: str):
        self._agent_id = agent_id
        self.token_manager = TokenManager(corpid, corpsecret)

    @staticmethod
    def get_oauth_url(corpid: str, redirect_uri: str, state: str = "", agentid: int = 0) -> str:
        """Generate WeCom QR code scan login URL for web browser.

        Uses qrConnect endpoint which shows a QR code for the user to scan
        with their WeCom mobile app, rather than OAuth2 authorize which
        requires the WeCom in-app browser.
        """
        encoded_uri = quote(redirect_uri, safe="")
        url = (
            f"{WECOM_QRCONNECT_BASE}/qrConnect"
            f"?appid={corpid}"
            f"&agentid={agentid}"
            f"&redirect_uri={encoded_uri}"
            f"&state={state}"
        )
        return url

    def get_user_id_by_code(self, code: str) -> dict:
        """Exchange OAuth code for user info (UserId, DeviceId).

        Returns dict like {"UserId": "...", "DeviceId": "..."}.
        """
        token = self.token_manager.get_valid_token()
        url = f"{WECOM_API_BASE}/user/getuserinfo?access_token={token}&code={code}"
        with httpx.Client() as client:
            resp = client.get(url)
        data = resp.json()
        if data.get("errcode", 0) != 0:
            raise WeComAPIError(data["errcode"], data.get("errmsg", "unknown"))
        return data

    def send_textcard_message(
        self,
        touser: str,
        title: str,
        description: str,
        url: str,
        btntxt: str = "查看详情",
    ) -> dict:
        token = self.token_manager.get_valid_token()
        payload = {
            "touser": touser,
            "msgtype": "textcard",
            "agentid": self._agent_id,
            "textcard": {
                "title": title,
                "description": description,
                "url": url,
                "btntxt": btntxt,
            },
        }
        try:
            return self._do_send(token, payload)
        except WeComAPIError as e:
            if e.errcode in (42001, 40014):
                logger.info("Token expired, refreshing and retrying...")
                self.token_manager._token = None
                token = self.token_manager.get_valid_token()
                return self._do_send(token, payload)
            raise

    def _do_send(self, token: str, payload: dict) -> dict:
        url = f"{WECOM_API_BASE}/message/send?access_token={token}"
        with httpx.Client() as client:
            resp = client.send(httpx.Request("POST", url, json=payload))
        data = resp.json()
        if data.get("errcode", 0) != 0:
            raise WeComAPIError(data["errcode"], data.get("errmsg", ""))
        return data
