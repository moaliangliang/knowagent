"""Windchill XML 配置解析器。

读取 windchill_config.xml，将 Windchill 连接参数和字段映射
解析为 Python 数据类。

XML 配置路径优先级:
1. WINDCHILL_CONFIG_PATH 环境变量
2. 同级目录下的 windchill_config.xml
"""

import os
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Optional

_CONFIG_ENV_VAR = "WINDCHILL_CONFIG_PATH"


@dataclass
class ConnectionConfig:
    """Windchill REST 连接配置。"""
    url: str = ""
    auth_type: str = "basic"  # basic | session
    username: str = ""
    password: str = ""
    timeout: int = 30
    verify_ssl: bool = True


@dataclass
class SyncConfig:
    """数据同步配置。"""
    drawing_folders: list[str] = field(default_factory=list)
    bom_view: str = "设计"
    sync_bom: bool = True
    sync_files: bool = False
    download_path: str = "uploads/windchill"
    default_folder: str = "windchill"


@dataclass
class FieldMapping:
    """单个字段映射。"""
    wc: str = ""
    platform: str = ""


@dataclass
class MappingConfig:
    """字段映射配置。"""
    drawing_fields: list[FieldMapping] = field(default_factory=list)
    bom_fields: list[FieldMapping] = field(default_factory=list)


@dataclass
class WindchillConfig:
    """完整的 Windchill 集成配置。"""
    connection: ConnectionConfig = field(default_factory=ConnectionConfig)
    sync: SyncConfig = field(default_factory=SyncConfig)
    mapping: MappingConfig = field(default_factory=MappingConfig)


def _find_config_path() -> str:
    """查找配置文件路径。"""
    env_path = os.environ.get(_CONFIG_ENV_VAR)
    if env_path and os.path.isfile(env_path):
        return env_path
    # Fallback: 同级目录
    fallback = os.path.join(os.path.dirname(__file__), "windchill_config.xml")
    if os.path.isfile(fallback):
        return fallback
    return fallback


def load_config(config_path: Optional[str] = None) -> WindchillConfig:
    """加载并解析 Windchill XML 配置。

    Args:
        config_path: 配置文件路径。为 None 时自动查找。

    Returns:
        WindchillConfig 数据类实例。
    """
    path = config_path or _find_config_path()
    if not os.path.isfile(path):
        import logging
        logging.getLogger(__name__).warning(
            "Windchill config not found at %s, using defaults", path
        )
        return WindchillConfig()

    tree = ET.parse(path)
    root = tree.getroot()

    config = WindchillConfig()
    config.connection = _parse_connection(root)
    config.sync = _parse_sync(root)
    config.mapping = _parse_mapping(root)

    return config


def _parse_connection(root: ET.Element) -> ConnectionConfig:
    conn = ConnectionConfig()
    elem = root.find("connection")
    if elem is None:
        return conn

    url_el = elem.find("url")
    if url_el is not None and url_el.text:
        conn.url = url_el.text.strip().rstrip("/")

    auth_el = elem.find("auth")
    if auth_el is not None:
        conn.auth_type = auth_el.get("type", "basic")
        user_el = auth_el.find("username")
        if user_el is not None and user_el.text:
            conn.username = user_el.text.strip()
        pw_el = auth_el.find("password")
        if pw_el is not None and pw_el.text:
            conn.password = pw_el.text.strip()

    timeout_el = elem.find("timeout")
    if timeout_el is not None and timeout_el.text:
        try:
            conn.timeout = int(timeout_el.text.strip())
        except ValueError:
            pass

    ssl_el = elem.find("verify-ssl")
    if ssl_el is not None and ssl_el.text:
        conn.verify_ssl = ssl_el.text.strip().lower() == "true"

    return conn


def _parse_sync(root: ET.Element) -> SyncConfig:
    sync = SyncConfig()
    elem = root.find("sync")
    if elem is None:
        return sync

    folders_el = elem.find("drawing-folders")
    if folders_el is not None:
        sync.drawing_folders = [
            f.text.strip() for f in folders_el.findall("folder") if f.text
        ]

    bv_el = elem.find("bom-view")
    if bv_el is not None and bv_el.text:
        sync.bom_view = bv_el.text.strip()

    sb_el = elem.find("sync-bom")
    if sb_el is not None and sb_el.text:
        sync.sync_bom = sb_el.text.strip().lower() == "true"

    sf_el = elem.find("sync-files")
    if sf_el is not None and sf_el.text:
        sync.sync_files = sf_el.text.strip().lower() == "true"

    dl_el = elem.find("download-path")
    if dl_el is not None and dl_el.text:
        sync.download_path = dl_el.text.strip()

    df_el = elem.find("default-folder")
    if df_el is not None and df_el.text:
        sync.default_folder = df_el.text.strip()

    return sync


def _parse_mapping(root: ET.Element) -> MappingConfig:
    mapping = MappingConfig()
    elem = root.find("mapping")
    if elem is None:
        return mapping

    drawing_el = elem.find("drawing")
    if drawing_el is not None:
        for f_el in drawing_el.findall("field"):
            mapping.drawing_fields.append(FieldMapping(
                wc=f_el.get("wc", ""),
                platform=f_el.get("platform", ""),
            ))

    bom_el = elem.find("bom")
    if bom_el is not None:
        for f_el in bom_el.findall("field"):
            mapping.bom_fields.append(FieldMapping(
                wc=f_el.get("wc", ""),
                platform=f_el.get("platform", ""),
            ))

    return mapping
