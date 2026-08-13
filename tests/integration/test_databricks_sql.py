import os

import pytest


@pytest.mark.integration
def test_catalog_reachable():
    if os.getenv("FINANCE_RUN_INTEGRATION") != "1":
        pytest.skip("defina FINANCE_RUN_INTEGRATION=1 para testar o workspace")
    from databricks.sdk import WorkspaceClient

    w = WorkspaceClient(profile=os.getenv("DATABRICKS_CONFIG_PROFILE", "DEFAULT"))
    catalogs = [c.name for c in w.catalogs.list()]
    assert "financial_analytics" in catalogs
