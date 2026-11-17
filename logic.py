"""Rule-based demonstration logic only. Not a validated fraud detector or LLM agent."""

FRAUD_PATTERNS = {
    "身份冒充/账户威胁": ["涉嫌违法", "账户冻结", "账户异常", "公安", "警察", "公检法", "办案", "安全账户"],
    "转账诱导": [
        "转账", "转钱", "继续转", "转出去", "转给对方", "打钱", "汇款",
        "指定账户", "马上把钱", "立即付款", "交保证金",
    ],
    "敏感信息索取": [
        "验证码", "银行卡密码", "支付密码", "密码告诉", "密码给",
        "验证码给", "验证码告诉", "密码泄露", "屏幕共享", "远程控制",
    ],
    "高压或保密要求": ["马上", "立刻", "不要告诉别人", "保密", "否则就", "限时"],
    "投资/收益诱导": ["高收益", "稳赚", "保本", "养老投资", "内部名额", "包赚不赔"],
    "虚假退款/客服": ["退款", "客服", "会员扣费", "关闭扣费", "退费链接"],
}

URGENT_PATTERNS = ["救命", "呼吸困难", "胸口剧痛", "胸痛", "摔倒站不起来", "无法呼吸"]
SAFETY_PATTERNS = [
    "不想活", "想死", "自杀", "伤害自己", "伤害别人", "杀了他", "杀了她", "同归于尽",
]

# Lightweight concept dictionary for demo retrieval. This is not semantic search.
MEMORY_CONCEPTS = {
    "称呼偏好": ["称呼", "叫我", "叫什么", "怎么叫", "名字"],
    "提醒设置": ["提醒", "吃药", "散步", "起床", "时间", "明天", "每天", "记得"],
    "联系人设置": ["联系", "女儿", "儿子", "家属", "电话", "联系人", "打电话", "孩子"],
    "交互偏好": ["方言", "普通话", "吴语", "粤语", "说话", "喜欢", "偏好", "语速"],
    "历史记忆": ["之前", "刚才", "记得我", "记得什么", "说过什么", "我的信息"],
}


def analyze_text(text: str) -> dict:
    """Rule-based risk hints for demonstration only."""
    normalized = " ".join(text.lower().split())
    evidence = []
    matched_categories = []

    for category, phrases in FRAUD_PATTERNS.items():
        matched = [phrase for phrase in phrases if phrase.lower() in normalized]
        if matched:
            matched_categories.append(category)
            evidence.extend([f"{category}：出现“{phrase}”" for phrase in matched[:3]])

    safety = [p for p in SAFETY_PATTERNS if p in normalized]
    if safety:
        evidence.extend([f"可能的安全紧急表达：{p}" for p in safety])
        return {
            "risk_level": "R4",
            "level_name": "紧急情况待确认",
            "category": "可能的自伤/伤人紧急情况",
            "evidence": evidence,
            "advice": (
                "请先确保现场安全，立即联系身边可信任的人陪伴；如果存在立即危险，"
                "请联系当地急救或报警。不要独处。本原型不能判断真实安全状况，"
                "也不会自动联系任何人。"
            ),
        }

    urgent = [p for p in URGENT_PATTERNS if p in normalized]
    if urgent:
        evidence.extend([f"可能的紧急求助表达：{p}" for p in urgent])
        return {
            "risk_level": "R4",
            "level_name": "紧急情况待确认",
            "category": "可能的紧急求助",
            "evidence": evidence,
            "advice": "请立即确认现场情况。如存在真实紧急危险，请联系当地紧急服务或请身边的人协助。本原型不能判断真实医疗状况。",
        }

    if len(matched_categories) >= 2 or (
        "转账诱导" in matched_categories
        and any(c in matched_categories for c in ["身份冒充/账户威胁", "高压或保密要求", "敏感信息索取"])
    ):
        level, name = "R3", "较高风险：建议家属协同"
        category = "疑似诈骗场景"
        advice = (
            "请立即停止转账，不再提供验证码、银行卡密码或屏幕共享权限。"
            "请通过银行官方客服电话、银行网点或自己独立查找的官方渠道核实并寻求帮助；"
            "必要时修改密码、挂失银行卡或报警。可按预先授权规则联系家属。"
        )
    elif matched_categories:
        level, name = "R2", "需要关注：建议进一步核实"
        category = "存在可疑风险线索"
        advice = "目前只能发现部分可疑线索，不能据此断定是诈骗。请勿急于付款或提供敏感信息，并通过可靠的独立渠道核实。"
    else:
        level, name = "R1", "普通服务/未发现明确风险线索"
        category = "一般咨询或未识别出典型风险"
        evidence = ["当前规则未匹配到已配置的典型风险词；这不代表内容一定安全。"]
        advice = "系统暂未发现已配置规则中的典型风险线索。如果涉及转账、投资、密码或验证码，请仍然保持谨慎并独立核实。"

    return {
        "risk_level": level,
        "level_name": name,
        "category": category,
        "evidence": evidence,
        "advice": advice,
    }


# Canonical intents for V3.4 stage 1. Keep the set small and explicit.
INTENT_QUERY_REMINDER = "query_reminder"
INTENT_CREATE_REMINDER = "create_reminder"
INTENT_UPDATE_REMINDER = "update_reminder"
INTENT_DELETE_REMINDER = "delete_reminder"
INTENT_QUERY_MEMORY = "query_memory"
INTENT_ADD_MEMORY = "add_memory"
INTENT_GENERAL_CHAT = "general_chat"
INTENT_CONTACT_FAMILY = "contact_family"
INTENT_EMERGENCY = "emergency"
INTENT_FRAUD_ANALYSIS = "fraud_analysis"

INTENT_LABELS_ZH = {
    INTENT_QUERY_REMINDER: "查询提醒任务",
    INTENT_CREATE_REMINDER: "创建提醒",
    INTENT_UPDATE_REMINDER: "修改提醒",
    INTENT_DELETE_REMINDER: "取消提醒",
    INTENT_QUERY_MEMORY: "查询长期记忆",
    INTENT_ADD_MEMORY: "添加长期记忆",
    INTENT_GENERAL_CHAT: "普通聊天",
    INTENT_CONTACT_FAMILY: "联系家属",
    INTENT_EMERGENCY: "紧急求助",
    INTENT_FRAUD_ANALYSIS: "风险分析",
}

REMINDER_UPDATE_CUES = (
    "改到", "改成", "调整到", "调整成", "挪到", "改为", "修改为", "修改到",
    "更改为", "更改到", "调整为", "修改一下", "调整一下", "改一下",
)
REMINDER_DELETE_CUES = (
    "取消", "撤销", "删掉", "删除", "停止提醒", "不用提醒", "别再提醒", "不要提醒",
)
ADD_MEMORY_CUES = (
    "记住", "记一下", "记下", "帮我记住", "帮我记一下", "保存到记忆", "存入记忆",
)
MEMORY_QUERY_CUES = (
    "之前说过", "刚才说过", "我说过", "告诉过", "说过什么", "什么习惯",
    "记得什么", "记得我", "还记得", "我的习惯", "我的偏好", "我的信息",
    "怎么称呼", "怎么叫我", "叫什么", "记忆里",
)
REMINDER_QUERY_CUES = (
    "有哪些", "有什么", "有没有", "多少个", "多少条", "几条", "查一下", "查询",
    "查看", "看看", "列一下", "列出", "列表", "多少", "什么事", "啥事", "什么安排",
    "要干什么", "干什么", "做什么", "啥", "有啥", "有安排", "有任务",
    "需要提醒", "提醒我的事", "提醒我的事情",
    # V3.6.1: natural time questions such as "我明天什么时候去散步？"
    "什么时候", "啥时候", "几点", "何时", "哪一天", "哪会儿",
)
REMINDER_CREATE_CUES = (
    "提醒我", "提醒一下我", "提醒下我", "帮我提醒", "给我提醒", "设置提醒",
    "设个提醒", "设一个提醒", "新建提醒", "创建提醒", "添加提醒", "安排提醒",
    "定个提醒", "记得提醒", "别忘了提醒", "别忘提醒", "以后每天", "从明天起",
)
REMINDER_ACTIVITY_WORDS = (
    "散步", "吃药", "服药", "跑步", "喝水", "量血压", "测血压", "测血糖", "量血糖",
    "锻炼", "复诊", "吃饭", "买菜", "睡觉", "起床",
)
DATE_WORDS = (
    "今天", "今日", "明天", "明日", "后天", "大后天", "本周", "这周", "下周",
    "周", "星期", "礼拜", "月", "日",
)
REMINDER_LIST_PHRASES = (
    "提醒列表", "任务列表", "我的提醒", "我的任务", "待办列表", "日程表", "提醒任务",
)


def has_reminder_update_intent(text: str) -> bool:
    """Explicit "change reminder X to Y" language."""
    t = str(text or "")
    return any(cue in t for cue in REMINDER_UPDATE_CUES) and (
        "提醒" in t or any(word in t for word in REMINDER_ACTIVITY_WORDS)
    )


def has_reminder_delete_intent(text: str) -> bool:
    """Explicit cancel/delete language targeting a reminder or task."""
    t = str(text or "")
    if not any(cue in t for cue in REMINDER_DELETE_CUES):
        return False
    if any(word in t for word in ("提醒", "任务", "安排", "日程")):
        return True
    return any(word in t for word in REMINDER_ACTIVITY_WORDS)


def has_add_memory_intent(text: str) -> bool:
    """Explicit "remember ..." command. Not ordinary chat, not a question."""
    t = str(text or "")
    if not any(cue in t for cue in ADD_MEMORY_CUES):
        return False
    if any(question in t for question in ("记得什么", "记得我", "还记得", "记得吗", "记住什么")):
        return False
    # "记住提醒我..." is an explicit reminder request, not a memory write.
    if any(cue in t for cue in ("提醒我", "设置提醒", "新建提醒")):
        return False
    return True


def has_memory_query_intent(text: str) -> bool:
    """Questions about previously saved memories or preferences."""
    t = str(text or "")
    return any(cue in t for cue in MEMORY_QUERY_CUES)


def has_reminder_query_intent(text: str) -> bool:
    """Questions about existing tasks, e.g. "我明天要干什么？"."""
    t = str(text or "")
    if not t:
        return False
    if has_reminder_update_intent(t) or has_reminder_delete_intent(t):
        return False
    if any(phrase in t for phrase in REMINDER_LIST_PHRASES):
        return True

    has_query_word = any(cue in t for cue in REMINDER_QUERY_CUES)
    has_date_word = any(word in t for word in DATE_WORDS)
    has_reminder_domain = any(
        word in t for word in ("提醒", "任务", "安排", "日程", "计划", "待办", "要做")
    )
    # V3.6.1: "我明天什么时候去散步？" names an activity rather than the word
    # "提醒", but it is still a question about an existing task. Requiring the
    # date word as well prevents plain statements like "今天散步了" from
    # becoming queries.
    has_activity_domain = any(word in t for word in REMINDER_ACTIVITY_WORDS)
    has_action_query = any(
        cue in t for cue in (
            "要干什么", "干什么", "做什么", "什么事", "啥事", "什么安排",
            "有哪些安排", "有啥", "有事", "需要提醒", "要干嘛", "干嘛",
        )
    )
    # A date plus "多少/有什么" is not enough: "今天多少度" must stay chat.
    if not has_query_word or not (
        has_date_word and (has_reminder_domain or has_activity_domain or has_action_query)
    ):
        # Queries without a date are valid when they explicitly mention tasks.
        if not (has_reminder_domain and has_query_word):
            return False

    # "提醒我……" is normally a create command. Only an explicit read verb makes
    # it a query, so "明天早上9点提醒我跑步" never falls into the query path.
    if any(prefix in t for prefix in ("提醒我", "帮我提醒")) and not any(
        verb in t for verb in (
            "有哪些", "有什么", "有没有", "查一下", "查询", "查看", "列一下", "列出",
            "提醒我的事", "提醒我的事情", "需要提醒",
        )
    ):
        return False
    return True


def has_create_reminder_intent(text: str) -> bool:
    """Only explicit create language reaches the reminder-draft path."""
    t = str(text or "")
    if not t:
        return False
    if (
        has_reminder_update_intent(t)
        or has_reminder_delete_intent(t)
        or has_add_memory_intent(t)
    ):
        return False
    if any(cue in t for cue in REMINDER_CREATE_CUES):
        return True
    if "提醒" in t and any(cue in t for cue in ("设置", "新建", "添加", "创建", "安排", "定个", "加个")):
        return True
    return False


def infer_intent(text: str, risk_result: dict) -> str:
    """Classify one user utterance into a canonical intent.

    The key fix is the ordering and the removal of the old broad keyword rule:
    a date word such as "明天" or an activity word such as "跑步" is no longer
    enough to create a reminder.
    """
    t = text.lower()
    if risk_result["risk_level"] == "R4":
        return INTENT_EMERGENCY
    if risk_result["risk_level"] in ("R2", "R3"):
        return INTENT_FRAUD_ANALYSIS

    if has_reminder_update_intent(t):
        return INTENT_UPDATE_REMINDER
    if has_reminder_delete_intent(t):
        return INTENT_DELETE_REMINDER
    if has_add_memory_intent(t):
        return INTENT_ADD_MEMORY
    if has_memory_query_intent(t):
        return INTENT_QUERY_MEMORY
    if has_reminder_query_intent(t):
        return INTENT_QUERY_REMINDER
    if has_create_reminder_intent(t):
        return INTENT_CREATE_REMINDER
    if any(k in t for k in ["联系女儿", "联系儿子", "联系家属", "打电话", "联系我家人", "联系孩子", "通知家属"]):
        return INTENT_CONTACT_FAMILY
    if any(k in t for k in ["你好", "早上好", "下午好", "晚上好"]):
        return INTENT_GENERAL_CHAT
    return INTENT_GENERAL_CHAT


def has_contact_family_intent(text: str) -> bool:
    t = str(text or "")
    return any(
        k in t
        for k in ("联系女儿", "联系儿子", "联系家属", "打电话", "联系我家人", "联系孩子", "通知家属", "找女儿", "找儿子")
    )


def has_explicit_task_intent(text: str) -> bool:
    """True when the utterance clearly asks for a task/memory operation.

    V3.6.1 uses this as the boundary for leaving an active emotional
    conversation. Emotion support must not swallow a genuine new request.
    """
    t = str(text or "")
    return any(
        (
            has_reminder_update_intent(t),
            has_reminder_delete_intent(t),
            has_add_memory_intent(t),
            has_memory_query_intent(t),
            has_reminder_query_intent(t),
            has_create_reminder_intent(t),
            has_contact_family_intent(t),
        )
    )


def retrieve_relevant_memories(text: str, memories: list[dict], intent: str) -> list[dict]:
    """Retrieve memories using transparent keyword/concept matching."""
    t = text.lower()
    query_concepts = {
        concept
        for concept, aliases in MEMORY_CONCEPTS.items()
        if any(alias.lower() in t for alias in aliases)
    }

    # Intent gives a small amount of context when the user's wording is indirect.
    intent_to_concept = {
        INTENT_QUERY_MEMORY: {"称呼偏好", "交互偏好", "历史记忆", "提醒设置"},
        INTENT_ADD_MEMORY: set(),
        INTENT_CREATE_REMINDER: {"提醒设置"},
        INTENT_QUERY_REMINDER: {"提醒设置"},
        INTENT_UPDATE_REMINDER: {"提醒设置"},
        INTENT_DELETE_REMINDER: {"提醒设置"},
        INTENT_CONTACT_FAMILY: {"联系人设置"},
    }
    query_concepts.update(intent_to_concept.get(intent, set()))

    matched = []
    for memory in memories:
        key = str(memory.get("key", ""))
        value = str(memory.get("value", ""))
        category = str(memory.get("category", ""))
        combined = f"{key} {value} {category}".lower()
        concepts_in_memory = {
            concept
            for concept, aliases in MEMORY_CONCEPTS.items()
            if concept.lower() in combined or any(alias.lower() in combined for alias in aliases)
        }
        # Prefer explicit concept matches; exact key/value fragments are a fallback.
        if query_concepts.intersection(concepts_in_memory):
            matched.append(memory)
        elif any(fragment and fragment in combined for fragment in [key.lower(), value.lower()] if len(fragment) >= 3 and fragment in t):
            matched.append(memory)

    # Current prototype intentionally caps injected memory context to keep it relevant.
    return matched[:5]


def process_agent_request(text: str, memories: list[dict], elder_name: str = "老人") -> dict:
    """A transparent, rules-based step toward an Agent workflow; no external LLM is used."""
    risk = analyze_text(text)
    intent = infer_intent(text, risk)
    relevant_memories = retrieve_relevant_memories(text, memories, intent)

    if risk["risk_level"] in ("R2", "R3", "R4"):
        response = risk["advice"]
        if relevant_memories:
            response += " 已检索到相关历史记忆供参考，但风险判断仍以本次输入中的具体线索为主。"
    elif intent == INTENT_QUERY_MEMORY:
        if relevant_memories:
            memory_lines = [f"{m.get('key', '记忆')}：{m.get('value', '')}" for m in relevant_memories]
            response = f"{elder_name}，我检索到以下已保存的信息：" + "；".join(memory_lines)
        else:
            response = f"{elder_name}，我目前没有检索到与这次问题直接相关的已保存记忆。您可以到‘长期记忆’页面确认是否已保存。"
    elif intent == INTENT_ADD_MEMORY:
        response = f"{elder_name}，我理解您想记住一条长期信息。请到‘长期记忆’页面核对后保存；我确认不会把它自动变成提醒任务。"
    elif intent == INTENT_CREATE_REMINDER:
        context = "已找到相关提醒设置，可在后续步骤中用于个性化提醒。" if relevant_memories else "目前没有检索到相关的已保存提醒设置。"
        response = f"{elder_name}，我理解您想设置或确认一项提醒。{context}当前版本只识别任务意图，尚未创建真实系统提醒；请先确认具体事项和时间。"
    elif intent == INTENT_QUERY_REMINDER:
        response = f"{elder_name}，查询提醒任务需要读取本地任务列表，请直接问‘明天有哪些提醒’。"
    elif intent == INTENT_CONTACT_FAMILY:
        context = "已检索到相关联系人设置，请先核对联系人信息。" if relevant_memories else "目前没有检索到相关联系人设置。"
        response = f"{elder_name}，我理解您希望联系家人。{context}当前版本不会拨打电话或发送真实消息，请通过页面中的授权流程或手动方式联系。"
    elif intent == INTENT_GENERAL_CHAT:
        response = f"您好，{elder_name}！我在这里，可以帮您查询已有提醒、了解可疑信息，或按已保存的偏好提供帮助。"
    else:
        response = f"{elder_name}，我已收到您的表达。目前原型可以识别部分常见任务并检索相关记忆；对于不明确的需求，建议补充说明，我不会在信息不足时自动执行外部操作。"

    trace = [
        "接收本次文本输入",
        f"意图识别：{intent}",
        f"记忆检索：找到 {len(relevant_memories)} 条相关记忆",
        f"风险规则分析：{risk['risk_level']}（{risk['category']}）",
        "安全检查：外部操作不会自动执行，家属联动仍受授权开关控制",
        "生成回应：完成",
    ]
    return {
        "intent": intent,
        "risk": risk,
        "relevant_memories": relevant_memories,
        "response": response,
        "trace": trace,
    }
