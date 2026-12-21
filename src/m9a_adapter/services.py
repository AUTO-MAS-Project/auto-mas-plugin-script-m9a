#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team
#   SPDX-License-Identifier: AGPL-3.0-or-later

"""通过当前专项绑定的解析器调用 MaaFW 基础服务。"""

from maafw_interface.host.services import ServiceClient, ServiceSlot

PLUGIN_ID = "m9a_adapter"
SLOT = ServiceSlot(PLUGIN_ID)


def client(caller: str = "") -> ServiceClient:
    """经 :data:`SLOT` 调服务的客户端（每次调用都现取服务）；``caller`` 只进后端 debug 日志。"""

    return ServiceClient(SLOT, caller=caller)
