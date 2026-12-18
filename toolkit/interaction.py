"""Host-facing question payloads. Only the host can open a native dialog."""

DIRECTION = {
    "theme": ("主题与参考图", "想画什么，或想参考哪张图？", [
        ("AI 推荐", "根据用途构思一个原创主题"),
        ("我来描述", "补充想画的主角、场景或故事"),
        ("我有参考图", "上传图片或提供路径，保留想要的特征"),
    ]),
    "style": ("画风", "你更喜欢哪种画面质感？", []),
    "emotion": ("情绪", "你希望收到红包的人感受到什么？", [
        ("AI 推荐", "结合主题和送给谁来决定"),
        ("自定义", "用自己的话描述希望传达的感受"),
    ]),
    "motion": ("动静", "希望主封面怎样呈现？", [
        ("AI 推荐", "根据画面和用途决定是否需要动作"),
        ("静态", "用一张完整画面表现关键瞬间"),
        ("动态", "主角或核心物象有动作，先看短片"),
    ]),
}

REVIEW = ("效果确认", "看过主封面和聊天气泡后，你想怎么继续？", [
    ("满意，继续制作", "按当前方案完成约定内容"),
    ("调整画面", "保留方向，调整构图、细节或动作"),
    ("更换画风", "保留主题，换一种表现方式"),
    ("重新设计", "重新构思主视觉，保留已明确的要求"),
])


def _style_options(supplied: list[list[str]] | None):
    choices = [(name.strip(), detail.strip()) for name, detail in (supplied or [])]
    if choices and (len(choices) != 3 or len({name for name, _ in choices}) != 3
                    or len({detail for _, detail in choices}) != 3
                    or any(not name or not detail or name in ("AI 推荐", "交给 AI") for name, detail in choices)):
        raise ValueError("助手须给出三个不同的创作方向，每项附不同的画面描述")
    return [("AI 推荐", "按本次需求构思，不限于候选项")] + (
        choices or [("自定义", "补充想要的视觉特征或参考图")])


def dialog(stage: str, known: list[str], *, theme: str = "", context: str = "",
           styles: list[list[str]] | None = None, detailed: bool = False) -> dict:
    if stage == "direction":
        fields = []
        theme = theme.strip()
        missing = set(DIRECTION).difference(known)
        if theme:
            missing.discard("theme")
        if "style" in missing and not styles and (theme or context.strip() or "theme" in known):
            raise ValueError("助手须先按本次需求拟定三个方向，传入三组 --style-option 后再展示弹窗。无需向用户补问。")
        if detailed:
            for key, field in DIRECTION.items():
                if key not in missing:
                    continue
                if key == "style":
                    if not (theme or context.strip() or styles):
                        continue
                    field = (field[0], field[1], _style_options(styles))
                fields.append(field)
        elif "theme" in missing and not (context.strip() or styles):
            fields.append(DIRECTION["theme"])
        elif missing & {"style", "motion"}:
            options = [("交给 AI", "保留你的要求，其余由我安排，做好后看预览")]
            if styles and "style" in missing:
                options.extend(_style_options(styles)[1:])
            elif "motion" in missing and "style" not in missing:
                options.extend(DIRECTION["motion"][2][1:])
            fields.append(("创作方向", "想怎么设计红包封面？", options))
    elif stage == "review":
        fields = [REVIEW]
    else:
        raise ValueError("未知弹窗阶段")
    return {"questions": [
        {"header": header, "question": question,
         "options": [{"label": label, "description": desc} for label, desc in options]}
        for header, question, options in fields
    ]}
