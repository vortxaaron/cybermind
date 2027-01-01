from pathlib import Path
from missionlock_mcp.print_host_config import config


def test_host_config_only_exposes_gateway():
    cfg = config()
    assert list(cfg['mcpServers']) == ['missionlock']
    args = cfg['mcpServers']['missionlock']['args']
    assert len(args) == 1
    assert Path(args[0]).name == 'mcp_gateway_launcher.py'
