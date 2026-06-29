"""Fixtures globais de teste.

Isola cada teste do ambiente real: remove variáveis ``HIGHLIGHT_DAEMON_*`` e
redireciona o diretório de trabalho e a raiz do pacote para uma pasta temporária,
de modo que um arquivo ``.env`` real do projeto (com a senha do OBS) não vaze
para os testes.
"""

from __future__ import annotations

import pytest

from highlight_daemon.plugins import config as config_module

_ENV_VARS = (
    "HIGHLIGHT_DAEMON_OBS_PASSWORD",
    "HIGHLIGHT_DAEMON_CONFIG",
    "HIGHLIGHT_DAEMON_ENV",
)


@pytest.fixture(autouse=True)
def isolate_env(
    tmp_path_factory: pytest.TempPathFactory,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for var in _ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    workdir = tmp_path_factory.mktemp("isolated_cwd")
    monkeypatch.chdir(workdir)
    # Evita que _load_dotenv encontre o .env real do repositório.
    monkeypatch.setattr(config_module, "_PACKAGE_ROOT", workdir)
