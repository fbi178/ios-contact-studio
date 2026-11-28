# -*- coding: utf-8 -*-
"""
compat.py —— pymobiledevice3 跨版本兼容层
==========================================

实测差异（同一份后端代码要同时跑 9.16.0 和 11.66.1）：

* ``AfcService`` 的 ``listdir`` / ``set_file_contents`` / ``get_file_contents``
  / ``makedirs`` / ``rm`` 这类方法被内部装饰器包装：
  ``inspect.iscoroutinefunction()`` 返回 **False**，但**调用后返回是 coroutine**。
  → 不能靠 ``iscoroutinefunction`` 判断，必须"调用后看结果可不可等待"。

* ``close()`` 在不同版本有同步/异步两种实现。

* 9.x 的 ``create_using_usbmux`` 是 async；11.x 保持 async。
  个别服务（``AfcService``）在 11.x 里允许直接构造后同步使用。

本模块只做一件事：把"可能是 awaitable 的返回值"统一成"真正的值"。
"""
from __future__ import annotations

import inspect
from typing import Any, TypeVar

T = TypeVar("T")


async def maybe_await(value: T) -> T:
    """如果 value 是可等待对象就 await，否则原样返回。

    这是本项目访问 pymobiledevice3 的唯一入口 —— 因为
    ``inspect.iscoroutinefunction`` 在带装饰器的方法上不可靠。
    """
    if inspect.isawaitable(value):
        return await value
    return value


async def safe_close(obj: Any) -> None:
    """尽力关闭一个服务/lockdown，忽略所有异常。"""
    if obj is None:
        return
    fn = getattr(obj, "close", None)
    if fn is None:
        return
    try:
        await maybe_await(fn())
    except Exception:
        pass
