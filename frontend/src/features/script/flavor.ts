import type { Component } from 'vue'
import M9AGameUpdateField from './M9AGameUpdateField.vue'
import M9ALoginModeField from './M9ALoginModeField.vue'

// 通用 MFW、M9A、MSS 各存一份托管页，页面内容相同；不同的地方都放在这里，别的文件不写专项判断。

/** 新建托管时的默认名（含改名前的旧默认名）：还叫这些名字的，读到项目后换成项目名 */
export const DEFAULT_SCRIPT_NAMES: readonly string[] = ['新 M9A 托管', '新 M9A 脚本']

/** 弹窗挂在页面外，靠这个类名套上本插件的样式 */
export const MODAL_CLASS = 'mas-plugin-m9a_adapter'

/** 目录字段问号里那句「选什么目录」的词条 */
export const SOURCE_HINT_KEY = 'sourceHint'

/** 用模拟器时插在「等待时间」和截图 / 输入策略之间的字段，每个占一格，参数只有 panel */
export const ADB_EXTRA_FIELDS: readonly Component[] = [M9ALoginModeField, M9AGameUpdateField]

/** 控制配置最上面的提示，参数是当前控制方式的类型 controllerType 和取词函数 t */
export const CONTROL_NOTICE: Component | null = null
