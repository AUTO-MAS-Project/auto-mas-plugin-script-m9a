#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team
#   SPDX-License-Identifier: AGPL-3.0-or-later

"""通过当前专项绑定的解析器调用 MaaFW 基础服务。"""

from maafw_interface.host.services import ServiceClient, ServiceSlot

PLUGIN_ID = "m9a_adapter"
SLOT = ServiceSlot(PLUGIN_ID)

# 编辑页（托管页、引导页）用的项目服务，由 maafw_project_update 0.6.0 起提供。
PROJECT_STATUS = "maafw.project.v2.status"
PROJECT_IMPORT = "maafw.project.v2.import"
ENV_PREPARE = "maafw.runtime.v2.prepare"
UPDATE_MANUAL = "maafw.update.v2.manual"
UPDATE_JOB = "maafw.update.v2.manual_job"
UPDATE_CDK = "maafw.update.v2.mirror_cdk"


def client(caller: str = "") -> ServiceClient:
    """经 :data:`SLOT` 调服务的客户端（每次调用都现取服务）；``caller`` 只进后端 debug 日志。"""

    return ServiceClient(SLOT, caller=caller)
