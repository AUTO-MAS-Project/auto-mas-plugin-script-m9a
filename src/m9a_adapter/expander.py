#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team
#   SPDX-License-Identifier: AGPL-3.0-or-later

"""托管执行和停用保护。"""

from .manager import M9AManager

_ACTIVE = set()


def active_runs() -> int:
    return len(_ACTIVE)


class M9AExpander(M9AManager):
    async def check(self):
        from auto_mas_core.adapters.script import ScriptSkip
        from maafw_interface.host.project_texts import SKIP_UPDATING
        from maafw_interface.host.services import PROJECT_PEEK, script_request

        from .services import client

        # 项目此刻在不在更新：问项目服务（project_peek，看的是这个托管的视图）
        reply = await client("外壳检查").call(
            PROJECT_PEEK, script_request(str(self.script_info.script_id))
        )
        if reply.failed:
            # 拿不到服务（项目插件已停用或重载）：原来这里不会失败，按异常往上抛，文案是那句固定话
            raise RuntimeError(reply.message)
        if reply.get("updating"):
            return ScriptSkip(SKIP_UPDATING)
        return await super().check()

    async def main_task(self):
        _ACTIVE.add(self)
        try:
            await super().main_task()
        finally:
            _ACTIVE.discard(self)


async def _prefetch_check(config) -> list:
    return await M9AManager.check_prefetch(config)
