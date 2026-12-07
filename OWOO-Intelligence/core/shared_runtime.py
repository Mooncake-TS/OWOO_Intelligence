"""One versioned read-only ERP dataset for all screens."""
import json, logging, time
from pathlib import Path
import streamlit as st
from .loader import signature
from .engine import prepare
from .theme_adapter import theme_data
POLICY_VERSION = 'unified-v2.0'
def make_revision(root, cfg):
    root = Path(root).expanduser().resolve()
    return (str(root), signature(root), json.dumps(cfg, ensure_ascii=False, sort_keys=True), POLICY_VERSION)
@st.cache_resource(show_spinner='공통 ERP 원본 준비 중…', max_entries=1)
def load_shared(path, files, config_json, policy_version):
    started = time.monotonic()
    result = prepare(Path(path), json.loads(config_json), progress=lambda n, label: logging.info('OWOO %.0f%% %s', n * 100, label))
    logging.info('OWOO shared data ready: %.1fs', time.monotonic() - started)
    return result
@st.cache_data(show_spinner=False, max_entries=1)
def load_theme_frames(revision, _shared):
    return theme_data(_shared)
