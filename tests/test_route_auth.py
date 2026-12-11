"""鉴权覆盖断言：除了明确公开的端点，其余全部必须要求登录。

为什么这么写：
    这轮已经栽过两次——检查记录 8 个端点没有 get_current_user，
    标注接口不仅能匿名写文件还能路径穿越。靠人记"哪个接口加了鉴权"不可靠，
    所以把全站路由摊平，除公开白名单外一律断言必须带 get_current_user。

白名单里每加一条，都要有理由。加的时候问自己：这个端点被陌生人打，
最坏情况是什么？
"""
import pytest

from app.auth import get_current_user

# 明确允许匿名访问的端点，其余一律要求登录
PUBLIC_PATHS = {
    "/api/user/register",  # 注册本身
    "/api/user/login",     # 登录本身
    "/api/qa/ask",         # 非流式问答，README 已声明公开
}


def _collect_routers():
    from app.routers import dataset_api, inspection, qa, user

    routers = [
        qa.router,
        user.router,
        user.frontend_router,
        inspection.router,
        inspection.frontend_router,
        dataset_api.router,
    ]
    # image_inspect 会 import ultralytics，CI 里没装就跳过，本地会真的检查
    try:
        from app.routers import image_inspect

        routers.append(image_inspect.router)
    except Exception:  # pragma: no cover - 仅 CI 环境触发
        pass
    return routers


def _routes():
    seen = []
    for router in _collect_routers():
        for route in router.routes:
            methods = sorted(getattr(route, "methods", []) or [])
            path = getattr(route, "path", "")
            seen.append(pytest.param(route, methods[0] if methods else "?", path,
                                     id=f"{(methods[0] if methods else '?'):<6} {path}"))
    return seen


def _dependency_calls(route):
    """收集路由的全部依赖，**递归**。

    只看直接依赖会误判：用 get_admin_user 的端点，get_current_user 藏在
    get_admin_user 内部，直接依赖里看不到它。
    """
    seen = set()

    def walk(dependant):
        for sub in dependant.dependencies:
            if sub.call is not None:
                seen.add(sub.call)
            walk(sub)

    walk(route.dependant)
    return seen


@pytest.mark.parametrize("route,method,path", _routes())
def test_every_non_public_route_requires_login(route, method, path):
    if path in PUBLIC_PATHS:
        pytest.skip(f"{method} {path} 在公开白名单里")
    assert get_current_user in _dependency_calls(route), (
        f"{method} {path} 没有 get_current_user 依赖，未登录即可访问。"
        f"要公开请显式加进 PUBLIC_PATHS 并写清理由。"
    )
