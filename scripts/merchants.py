# -*- coding: utf-8 -*-
"""商户归一化知识库与订阅判定规则。"""

import re

# (正则, 规范名, 分类)。正则按顺序匹配交易对方名称。
NORMALIZE_RULES = [
    (r"喜马拉雅", "喜马拉雅", "音频"),
    (r"iCloud", "iCloud", "云存储"),
    (r"^Apple$", "Apple", "苹果"),
    (r"剪映", "剪映", "视频工具"),
    (r"WPS|金山办公", "WPS", "办公"),
    (r"哔哩哔哩", "哔哩哔哩", "视频"),
    (r"网易UU加速器", "网易UU加速器", "工具"),
    (r"腾讯文档", "腾讯文档", "办公"),
    (r"深圳市腾讯计算机系统", "腾讯(会员/文档)", "腾讯"),
    (r"深圳市腾讯天游科技", "腾讯天游(游戏)", "游戏"),
    (r"杭州深度求索", "DeepSeek", "AI"),
    (r"阿里云", "阿里云", "云"),
    (r"逍遥一下", "屏幕分享", "工具"),
    (r"心动网络", "心动网络", "游戏"),
    (r"网易BUFF", "网易BUFF", "游戏"),
    (r"老虎游戏平台", "老虎游戏平台", "游戏"),
    (r"吉林联通", "中国联通", "话费"),
    (r"美团", "美团", "外卖"),
    (r"肯德基", "肯德基", "餐饮"),
    (r"必胜客", "必胜客", "餐饮"),
    (r"麦当劳", "麦当劳", "餐饮"),
    (r"蜜雪冰城", "蜜雪冰城", "餐饮"),
    (r"高德打车", "高德打车", "出行"),
    (r"超市", "超市", "日用"),
    (r"便利店", "便利店", "日用"),
    (r"Luckin|瑞幸", "瑞幸咖啡", "餐饮"),
    (r"小猫云签", "小猫云签", "工具"),
    (r"莫停之科技|Windows优化大师", "Windows优化大师", "工具"),
    (r"若语科技|OfferSeek", "OfferSeek", "工具"),
    (r"链动小铺", "链动小铺", "其他"),
]

SUB_KEYWORD = re.compile(
    r"订阅|会员|续费|包月|包年|月卡|年卡|连续包月|连续包年|自动扣款|大会员|超级会员|VIP",
    re.I,
)
YEAR_KEYWORD = re.compile(r"包年|年卡|年费|连续包年", re.I)
MONTH_KEYWORD = re.compile(r"包月|月卡|连续包月|续费", re.I)
RECHARGE_KEYWORD = re.compile(r"充值", re.I)

MASKED_PATTERN = re.compile(r"^[a-z]\*{3}[0-9a-z]?$", re.I)
GRAY_KEYWORD = re.compile(
    r"日号|天号|代充|虚拟支付卡|续费专用|老客户续费|自动发货|代练|租号"
)

# 从商品说明里推断"它到底卖的是什么"，给灰色渠道换一个可读名字
GRAY_LABEL_RULES = [
    (r"claude ?code|claudecode", "Claude Code"),
    (r"wps", "WPS 会员"),
    (r"虚拟支付卡", "虚拟支付卡"),
    (r"流放之路|poe2|poe", "流放之路2"),
    (r"aippt", "AIPPT"),
    (r"kook", "KOOK"),
    (r"我的世界|minecraft", "Minecraft"),
    (r"代练", "游戏代练"),
    (r"代充", "游戏代充"),
    (r"租号", "账号租用"),
]

# 高频消费类目，不做订阅判定（除非命中订阅关键词）
CONSUMPTION_CATEGORIES = {
    "餐饮", "外卖", "日用", "出行", "超市", "便利店",
    "话费", "交通出行", "投资理财", "生活缴费",
}

CANCEL_OVERRIDE = {
    "Apple": "https://apps.apple.com/account/subscriptions",
    "iCloud": "https://apps.apple.com/account/subscriptions",
}


def normalize(name):
    name = str(name or "").strip()
    for pattern, canon, category in NORMALIZE_RULES:
        if re.search(pattern, name, re.I):
            return canon, category
    return name, "其他"


def is_masked(name):
    return bool(MASKED_PATTERN.search(str(name)))


def has_gray_keyword(text):
    return bool(GRAY_KEYWORD.search(str(text)))


def gray_label(text):
    text = str(text).lower()
    for pattern, label in GRAY_LABEL_RULES:
        if re.search(pattern, text):
            return label
    return None


def cancel_entry_for(name, sources):
    if name in CANCEL_OVERRIDE:
        return CANCEL_OVERRIDE[name]
    if "支付宝" in sources:
        return "支付宝：我的→设置→用户保护中心→免密支付/自动扣款"
    if "微信" in sources:
        return "微信：我→服务→钱包→支付设置→扣费服务"
    return "需在对应平台账号中心管理"
