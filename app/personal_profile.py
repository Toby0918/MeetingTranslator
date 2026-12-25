"""Build a local, editable evidence index. No network or original file copies."""
import json
import re
import tempfile
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from runtime import data_dir

CONTACT = re.compile(
    r"\S+@\S+|(?:https?://|www\.|linkedin\.com/|github\.com/)\S+|"
    r"(?:\+?\d[\s().-]*){9,}\d|sk-[\w-]+", re.I)
TOPICS = (
    ("背景", r"introduce|yourself|background|education|study|degree|college|school|university|major|毕业|大学|专业|学位|教育"),
    ("项目", r"projects?|built|implemented|developed|created|项目|开发|设计|制作"),
    ("协作", r"team\w*|collaborat\w*|conflict|disagree\w*|feedback|团队|协作|沟通|分歧"),
    ("困难", r"challeng\w*|difficult\w*|failure|mistake|problem|overcame|困难|挑战|解决|失败"),
    ("成果", r"proud|achievement|accomplish\w*|award\w*|improved|reduced|成果|成就|自豪|获奖|提升"),
    ("方向", r"goal\w*|future|career|motivat\w*|interest\w*|why|方向|希望|目标|未来|动机"),
    ("经历", r"experience|work\w*|intern\w*|job|实习|工作|经历"),
)
STOP = set("and the for how your have about what did you can could would tell were that this with from into".split())


def extract(path):
    path = Path(path)
    if path.stat().st_size > 10_000_000:
        raise ValueError("文件超过 10 MB，请粘贴文字。")
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        from pypdf import PdfReader
        pdf = PdfReader(path)
        if len(pdf.pages) > 20:
            raise ValueError("请导入不超过 20 页的简历。")
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
    elif suffix == ".docx":
        with ZipFile(path) as archive:
            name = "word/document.xml"
            if archive.getinfo(name).file_size > 8_000_000:
                raise ValueError("文档内容过大。")
            xml = ElementTree.fromstring(archive.read(name))
            text = "\n".join("".join(n.text or "" for n in p.findall(".//{*}t"))
                             for p in xml.findall(".//{*}p"))
    elif suffix in (".txt", ".md"):
        text = path.read_text("utf-8-sig")
    else:
        raise ValueError("请使用 PDF、DOCX 或 UTF-8 文本。")
    text = CONTACT.sub(" ", text).strip()
    if not text:
        raise ValueError("没有读到文字。扫描件请先转成文字再粘贴。")
    if len(text) > 30000:
        raise ValueError("内容超过三万字，请精简后粘贴。")
    return text


def location():
    return data_dir() / "my-profile.json"


def read_profile():
    try:
        obj = json.loads(location().read_text("utf8"))
        return compile_profile(obj["role"], obj["resume"], obj["stories"])
    except FileNotFoundError:
        return None


def compile_profile(role, resume, stories):
    from interview_answers import PRIVATE
    if len(role) > 150 or len(resume) + len(stories) > 30000:
        raise ValueError("岗位限 150 字，资料合计限三万字。")
    for field in (role, resume, stories):
        if CONTACT.search(field) or PRIVATE.search(field):
            raise ValueError("请删除联系方式、长数字、密钥或敏感信息后保存。")
    lines = []
    for raw in (stories, resume):
        for line in raw.splitlines():
            line = " ".join(line.split()).strip("•-* ")
            if len(line) >= 4 and line not in lines:
                lines.append(line)
    if not lines:
        raise ValueError("请至少填写一段经历或导入简历。")
    return dict(role=role.strip(), resume=resume.strip(), stories=stories.strip(), lines=lines)


def save_profile(role, resume, stories):
    obj = compile_profile(role, resume, stories)
    path = location()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(json.dumps({k: obj[k] for k in ("role", "resume", "stories")},
                                  ensure_ascii=False), "utf8")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)
    return obj


def evidence(obj, question):
    def terms(s):
        return set(re.findall(r"[a-z0-9+#]{3,}", s.lower())) - STOP

    def topics(s):
        return {name for name, pattern in TOPICS if re.search(pattern, s, re.I)}

    words, focus = terms(question), topics(question)
    ranked = []
    for i, line in enumerate(obj["lines"]):
        score = 4 * len(words & terms(line)) + 3 * len(focus & topics(line))
        if score:
            ranked.append((-score, i))
    indices = [i for _, i in sorted(ranked)[:3]]
    if not indices and re.search(r"\b(you|your)\b", question, re.I):
        indices = [i for i, line in enumerate(obj["lines"]) if re.search(r"[\u4e00-\u9fff]", line)][:3]
    if not indices and re.search(r"\b(yourself|background|resume|skills|hire you|fit|role|position)\b", question, re.I):
        indices = list(range(min(3, len(obj["lines"]))))
    facts = [obj["lines"][i][:450] for i in indices]
    data = {"question": question, "facts": facts, "_practice": True, "_personal": True}
    if obj["role"]:
        data["role"] = obj["role"]
    return [f"个人资料 {i+1}" for i in indices], data



def editor(view):
    import tkinter as tk
    from tkinter import filedialog, messagebox, simpledialog
    from tkinter.scrolledtext import ScrolledText
    from interview_caption import BG, PANEL, INK, MINT, TEXT, label, button, check

    if view.session:
        view.note.set("请先停止听取，再编辑资料。")
        return
    dialog = tk.Toplevel(view.root, bg=BG)
    dialog.title("我的面试资料")
    dialog.transient(view.root.winfo_toplevel())
    dialog.columnconfigure(0, weight=1)
    dialog.rowconfigure(3, weight=3)
    dialog.rowconfigure(5, weight=2)
    obj = (view.profile or {}).get("personal", {})
    style = dict(bg=PANEL, fg=INK, insertbackground=MINT, relief="flat", font=(TEXT, 11))
    line = dict(sticky="ew", padx=18, pady=5)
    label(dialog, "目标岗位与公司（选填）", 11, MINT).grid(row=0, **line)
    role = tk.Entry(dialog, **style)
    role.grid(row=1, **line)
    role.insert(0, obj.get("role", ""))
    bar = tk.Frame(dialog, bg=BG)
    bar.grid(row=2, **line)
    label(bar, "简历正文  ·  可直接粘贴或编辑", 11, MINT).pack(side="left")
    resume = ScrolledText(dialog, width=66, height=10, wrap="word", undo=True, **style)
    resume.grid(row=3, sticky="nsew", padx=18)
    resume.insert("1.0", obj.get("resume", ""))
    label(dialog, "补充经历  ·  遇到什么困难？你做了什么？结果怎样？每段一行。", 10).grid(row=4, **line)
    stories = ScrolledText(dialog, width=66, height=5, wrap="word", undo=True, **style)
    stories.grid(row=5, sticky="nsew", padx=18)
    stories.insert("1.0", obj.get("stories", ""))
    label(dialog, "请删去姓名、联系方式及保密信息。资料明文保存在本机。\n启用智能补答后，岗位和相关片段会发送到 OpenAI。", 10).grid(row=6, **line)
    actions = tk.Frame(dialog, bg=BG)
    actions.grid(row=7, **line)
    online = tk.BooleanVar(value=view.auto.get())
    check(actions, "本次启用 OpenAI 补答", online, lambda: None).pack(side="left")

    def guide():
        for topic, question in [
            ("背景", "你学过什么，或做过哪些工作？"),
            ("成果", "选一个最自豪的项目。你具体做了什么？结果如何？"),
            ("协作", "遇到团队分歧时，你是怎样沟通和解决的？"),
            ("困难", "分享一次遇到的困难和你从中学到的事。"),
            ("方向", "为什么申请这个岗位？你希望未来做什么？"),
        ]:
            value = simpledialog.askstring("补充经历 · " + topic, question + "\n可中英文作答。留空跳过，取消结束。", parent=dialog)
            if value is None:
                break
            if value.strip():
                stories.insert("end", "\n" + topic + " · " + value.strip())
                stories.see("end")


    def load():
        path = filedialog.askopenfilename(parent=dialog, filetypes=[("简历", "*.pdf *.docx *.txt *.md")])
        if not path:
            return
        try:
            text = extract(path)
        except Exception as exc:
            msg = str(exc) if type(exc) is ValueError else "无法读取，请尝试粘贴简历文字。"
            messagebox.showerror("导入失败", msg, parent=dialog)
            return
        if resume.get("1.0", "end-1c").strip() and not messagebox.askyesno(
                "替换简历", "替换编辑框中的正文？保存后才会生效。", parent=dialog):
            return
        resume.delete("1.0", "end")
        resume.insert("1.0", text)

    def finish(delete=False):
        from interview_answers import practice_profile
        try:
            if delete:
                if not messagebox.askyesno("删除个人资料", "删除本机导入的简历、岗位和补充经历？手动添加的题目将保留。", parent=dialog):
                    return
                location().unlink(missing_ok=True)
            else:
                save_profile(role.get(), resume.get("1.0", "end-1c"), stories.get("1.0", "end-1c"))
            view.profile = practice_profile()
        except (OSError, ValueError) as exc:
            messagebox.showerror("未完成", str(exc), parent=dialog)
            return
        dialog.destroy()
        view.auto.set(online.get() and not delete)
        view.clear()
        view.note.set("个人资料已删除" if delete else "个人资料已更新，可以输入问题了。")

    button(bar, "导入简历", load).pack(side="right")
    button(bar, "引导问答", guide).pack(side="right", padx=8)
    if location().exists():
        button(actions, "删除资料", lambda: finish(True)).pack(side="left")
    button(actions, "保存并更新", finish, True).pack(side="right")
    button(actions, "取消", dialog.destroy).pack(side="right", padx=8)
    dialog.bind("<Escape>", lambda _: dialog.destroy())
    dialog.grab_set()
    role.focus_set()
