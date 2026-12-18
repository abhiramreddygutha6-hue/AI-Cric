from app.database import Base
from app.main import app


def test_live_cricket_routes_and_tables_are_removed():
    paths = {route.path for route in app.routes if hasattr(route, "path")}

    assert not any(
        path.startswith(("/live", "/competitions", "/admin/live", "/admin/competitions"))
        for path in paths
    )
    assert not any(name.startswith("live_") for name in Base.metadata.tables)
