"""鉴权覆盖断言。

历史问题：/api/inspection 与 /api/inspections 共 8 个端点，一个都没有
`get_current_user` 依赖——不带 token 就能读全部检查记录、还能删除。
README 的接口表却写着「认证：是」。

这个文件把「检查记录的每个端点都必须登录」钉死，以后新加端点漏了会红。
"""
import pytest

from app.auth import get_current_user
from app.routers import inspection


def _routes():
    return list(inspection.router.routes) + list(inspection.frontend_router.routes)


def _dependency_calls(route):
    return {d.call for d in route.dependant.dependencies}


@pytest.mark.parametrize("route", _routes(), ids=lambda r: f"{sorted(r.methods)[0]} {r.path}")
def test_every_inspection_route_requires_login(route):
    assert get_current_user in _dependency_calls(route), (
        f"{route.path} 没有 get_current_user 依赖，未登录即可访问"
    )
