"""OIDC SSO authentication module.

Set these env vars to enable SSO login:
  OIDC_ISSUER=https://open.feishu.cn  (or your provider)
  OIDC_CLIENT_ID=your_client_id
  OIDC_CLIENT_SECRET=your_client_secret
  OIDC_SCOPE=openid email profile
  JWT_SECRET_KEY=your_secret_key       (auto-generated if not set)
"""
