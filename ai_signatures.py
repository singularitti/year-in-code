"""Find explicit AI credits in Git commit metadata.

The coding evidence kinds are coauthor, declaration, and author. Explicit
review credits and known review-bot identities use the separate review kind.
Known tools must appear in an attribution position, and ambiguous names
such as Claude and Devin need a stronger identity or an explicit AI verb.
Evidence strings may contain private information and belong in local caches.
"""

from functools import lru_cache
import re
import unicodedata


# These are anchored identity matches. The last field indicates a reviewer.
NAMES = (
    ("Claude", r"(?:anthropic )?claude (?:code|haiku|opus|sonnet)(?: [\w.]+)*"
               r"|claude \(anthropic(?: ai)?\)|anthropic claude", False),
    ("Codex", r"(?:openai )?codex(?: (?:cli|agent|app))?|chatgpt codex(?: connector)?"
              r"|gpt-[\w.]+(?:-[\w.]+)*-codex(?:-[\w.]+)*", False),
    ("ChatGPT", r"(?:openai )?chatgpt(?: [\w.]+)?", False),
    ("GitHub Copilot", r"(?:github )?copilot(?: (?:coding agent|swe agent|cli|chat|autofix powered by ai))?", False),
    ("Warp Oz", r"warp oz(?: agent)?", False),
    ("GitHub Copilot", r"(?:github )?copilot (?:pull request reviewer|review(?:er)?)", True),
    ("Gemini", r"(?:google )?gemini (?:cli|code assist|code assistant)(?: [\w.]+)*", False),
    ("Gemini", r"(?:google )?gemini(?: [\d.]+(?: (?:pro|flash))?)", False),
    ("Jules", r"(?:google jules|jules ai|jules bot)", False),
    ("Cursor", r"cursor(?: (?:agent|ai|bot))?|cursoragent", False),
    ("Windsurf", r"windsurf(?: cascade| (?:ai|agent))?|codeium|cascade ai", False),
    ("Aider", r"aider(?: (?:chat|bot))?(?: \([^()]+\))?", False),
    ("Devin", r"cognition(?: ai)? devin|devin (?:ai|bot)", False),
    ("OpenHands", r"openhands(?: (?:ai|agent|bot))?", False),
    ("Replit Agent", r"replit (?:agent|ai)", False),
    ("Amazon Q Developer", r"amazon q(?: developer)?|aws q(?: developer)?|amazon codewhisperer", False),
    ("Augment Code", r"augment (?:code|agent|ai)|auggie(?: cli)?", False),
    ("Kilo Code", r"kilo (?:code|code agent)", False),
    ("Cline", r"cline(?: (?:ai|agent|cli))?", False),
    ("Roo Code", r"roo (?:code|code agent)", False),
    ("Qwen Code", r"qwen (?:code|coder|cli)|qwen[\d.]+ coder", False),
    ("Kimi Code", r"kimi (?:code|cli)", False),
    ("OpenCode", r"opencode(?: (?:ai|agent|cli))?", False),
    ("Sourcegraph Cody", r"sourcegraph cody|cody ai", False),
    ("Amp", r"amp (?:code|agent)|sourcegraph amp", False),
    ("Tabnine", r"tabnine(?: (?:ai|agent))?", False),
    ("Trae", r"trae (?:ai|agent)|bytedance trae", False),
    ("Continue", r"continue\.dev|continue ai|continue agent", False),
    ("GitLab Duo", r"gitlab duo(?: (?:agent|cli))?", False),
    ("Zed Assistant", r"zed (?:ai|assistant|agent)", False),
    ("GitHub Spark", r"github spark(?: agent)?", False),
    ("OpenAI GPT", r"gpt-[\w.]+(?:-[\w.]+)*|openai (?:gpt-[\w.]+|o[1-9](?:-[\w.]+)*)", False),
    ("DeepSeek", r"deepseek(?:[- ](?:coder|r1|v[\d.]+)(?:[- ][\w.]+)*)?", False),
    ("CodeRabbit", r"coderabbit(?:ai| ai| bot| reviewer)?", True),
    ("AI (unspecified)", r"(?:an )?ai(?: coding)? (?:assistant|agent|bot)|(?:generative )?ai", False),
)
NAMES = tuple((tool, re.compile(pattern), review) for tool, pattern, review in NAMES)

ADDRESSES = {
    "noreply@anthropic.com": ("Claude", False),
    "claude@anthropic.com": ("Claude", False),
    "claude-code@anthropic.com": ("Claude", False),
    "codex@openai.com": ("Codex", False),
    "chatgpt@openai.com": ("ChatGPT", False),
    "aider@aider.chat": ("Aider", False),
    "cursoragent@cursor.com": ("Cursor", False),
    "cursoragent@cursor.sh": ("Cursor", False),
    "agent@cursor.com": ("Cursor", False),
    "oz-agent@warp.dev": ("Warp Oz", False),
    "bot@coderabbit.ai": ("CodeRabbit", True),
}

# Match canonical noreply identities only. A vendor domain by itself is not
# evidence, since vendor employees also author and coauthor ordinary commits.
NOREPLY = {
    "claude": ("Claude", False),
    "claude-code": ("Claude", False),
    "anthropic-claude": ("Claude", False),
    "openai-codex": ("Codex", False),
    "chatgpt-codex-connector": ("Codex", False),
    "copilot": ("GitHub Copilot", False),
    "github-copilot": ("GitHub Copilot", False),
    "copilot-swe-agent": ("GitHub Copilot", False),
    "copilot-pull-request-reviewer": ("GitHub Copilot", True),
    "gemini-code-assist": ("Gemini", False),
    "gemini-cli": ("Gemini", False),
    "google-labs-jules": ("Jules", False),
    "jules": ("Jules", False),
    "cursor": ("Cursor", False),
    "cursor-agent": ("Cursor", False),
    "windsurf": ("Windsurf", False),
    "aider": ("Aider", False),
    "devin-ai-integration": ("Devin", False),
    "devin-ai": ("Devin", False),
    "openhands": ("OpenHands", False),
    "openhands-agent": ("OpenHands", False),
    "augmentcode": ("Augment Code", False),
    "augment-code": ("Augment Code", False),
    "coderabbitai": ("CodeRabbit", True),
    "coderabbit": ("CodeRabbit", True),
}

COAUTHOR = re.compile(r"^co[ -]?authored[ -]?(?:by|with)\s*:\s*(.+)$", re.I)
DECLARATION = re.compile(
    r"^(?:(?:this (?:commit|change|code|patch|contribution) (?:was |is )?)?"
    r"(?:partially |fully )?(?:ai[ -])?(?:generated|created|written|implemented|"
    r"developed|drafted|made|assisted|powered|co[ -]created|pair[ -]programmed)"
    r"[ -]+(?:by|with|using)(?: (?:the )?help of)?"
    r"|ai[ -](?:assistant|agent|tool|co[ -]?author|attribution)|ai[ -]assisted[ -]by)"
    r"(?:\s*:\s*|\s+)(.+)$",
    re.I,
)
AI_FLAG = re.compile(
    r"^(?:this (?:commit|change|code|patch) (?:is |was )?)?"
    r"ai[ -](?:assisted|generated)(?: (?:commit|change|code|patch))?"
    r"(?:\s*:\s*(?:yes|true))?[.!]?$",
    re.I,
)
REVIEW = re.compile(r"^(?:ai[ -])?review(?:ed)?[ -]+(?:by|with)(?:\s*:\s*|\s+)(.+)$", re.I)
SIGNOFF = re.compile(r"^signed[ -]off[ -]by\s*:\s*(.+)$", re.I)
SESSION = re.compile(r"^claude-session:\s*https://claude\.ai/code/\S+$", re.I)
DISCLOSURES = (
    ("Claude", re.compile(r"assisted-by:\s*claude:claude-[\w.-]+", re.I)),
    ("Codex", re.compile(r"assisted-by:\s*gpt-[\w.-]+ via (?:openai )?codex", re.I)),
    ("ChatGPT", re.compile(r"ai assistance:\s*(?:openai )?chatgpt(?:[.!].*)?", re.I)),
    ("Claude", re.compile(r"ai disclosure:\s*(?:i|we) used claude to help (?:draft|write|implement) .+", re.I)),
    ("Claude", re.compile(r"(?:corrections|changes|fixes|patch) provided with (?:the )?help of claude(?: [\w.]+)?\.", re.I)),
)
# A subject can explicitly credit generated material, even when there is no
# separate trailer. Limit this to positive actions that introduce the material.
CONTENT = re.compile(
    r"^(?:(?:docs|feat|chore|fix)(?:\([^()]+\))?:\s*)?"
    r"(?:use|add|include|commit|import|apply|adopt|create|update)\s+(.+?)\s+"
    r"(?:generated|written|drafted|authored|created) (?:by|with|using) (.+)$", re.I,
)
NEGATIVE = re.compile(r"\b(?:not|never|avoid|without|whether|isn't|aren't|wasn't|weren't)\b", re.I)
# These hints are useful for manual review, but do not establish who wrote a change.
TAG = re.compile(r"^\[(?:codex|claude|copilot|cursor|chatgpt|gemini)\]\s+", re.I)
BRANCH = re.compile(
    r"^merge pull request #\d+ from [^/\s]+/(?:codex|claude|copilot|cursor|gemini)/\S+", re.I,
)
CHINESE_DECLARATION = re.compile(
    r"^(?:本(?:次提交|次修改|提交|修改|补丁)\s*)?由\s*(.+?)\s*"
    r"(?:辅助[编撰]写|协助[编撰]写|生成|编写|创建|协作完成|辅助完成)[。.]?$"
    r"|^(?:AI|人工智能)\s*(?:生成|辅助|协作|署名|助手|工具)\s*[:：]\s*(.+)$",
    re.I,
)
CHINESE_REVIEW = re.compile(r"^由\s*(.+?)\s*(?:审核|审查|审阅)[。.]?$", re.I)
PERSON = re.compile(r"^([^<>]*?)\s*<([^<>]+)>[.!]?$", re.I)
LINK = re.compile(r"\[([^\]]+)\]\(https?://[^)\s]+\)")
LEAD = re.compile(r"^(?:[-*+]\s+|🤖\ufe0f?\s*|✨\ufe0f?\s*)+")
CANDIDATE_TOOL = re.compile(
    r"\b(?:ai|llm|assist(?:ant|ed)?|agent|anthropic|claude|openai|codex|chatgpt|"
    r"copilot|gemini|cursor(?:agent)?|aider|devin|windsurf|codeium|coderabbit(?:ai)?|"
    r"jules|blackbox|tabnine|deepseek|qwen|openhands|kilo|cline|auggie|cascade|"
    r"cognition|lovable|replit|roo|opencode|mistral|le chat)\b|人工智能",
    re.I,
)
CANDIDATE_CONTEXT = re.compile(
    r"^(?:(?:this (?:commit|change|code|patch) (?:was |is )?)?(?:partly |partially |fully )?"
    r"(?:co[ -]?authored|generated|written|created|made|assisted|reviewed|signed-off|"
    r"committed|prepared|powered|drafted|authored|built|ai[ :：-]|llm[ :-]|using|"
    r"人工智能|由|本(?:次提交|次修改|提交|修改|补丁)))",
    re.I,
)


def _normalized(value):
    return unicodedata.normalize("NFKC", value).strip().casefold()


@lru_cache(maxsize=8192)
def _identity(name, email, *, declaration=False):
    name = _normalized(name)
    email = _normalized(email)
    if email in ADDRESSES:
        return ADDRESSES[email]
    noreply = re.fullmatch(r"(?:\d+\+)?([\w-]+)(\[bot\])?@users\.noreply\.github\.com", email)
    if noreply:
        login, bot = noreply.groups()
        if login in NOREPLY and (bot or login == "copilot"):
            return NOREPLY[login]
    bot_name = re.fullmatch(r"([\w-]+)\[bot\]", name)
    if bot_name and bot_name[1] in NOREPLY:
        return NOREPLY[bot_name[1]]
    if name.endswith(" (aider)"):
        return "Aider", False
    label = " ".join(name.replace("-", " ").split())
    for tool, pattern, reviewer in NAMES:
        if pattern.fullmatch(label) or pattern.fullmatch(name):
            return tool, reviewer
    if declaration and name in {"claude", "gemini", "devin", "jules", "windsurf", "qwen", "amp", "cody"}:
        return {"cody": "Sourcegraph Cody"}.get(name, name.title()), False
    return None


def _attributed(payload, *, declaration=False):
    value = LINK.sub(r"\1", payload).strip()
    if value.startswith(("**", "__")) and value.endswith(value[:2]):
        value = value[2:-2].strip()
    value = value.rstrip(".!。！ ")
    person = PERSON.fullmatch(value)
    if person:
        return _identity(*person.groups(), declaration=declaration)
    return _identity(value.strip("`*"), "", declaration=declaration)


def _message_lines(message):
    fence = None
    for raw in message.splitlines():
        line = raw.strip()
        if line.startswith(("```", "~~~")):
            if fence is None:
                fence = line[0]
            elif line[0] == fence:
                fence = None
        elif fence is None and line and not line.startswith(">"):
            cleaned = LEAD.sub("", line)
            if cleaned.startswith(("**", "__")) and cleaned.endswith(cleaned[:2]):
                cleaned = cleaned[2:-2]
            yield line, cleaned


def _evidence(line):
    if SESSION.fullmatch(line):
        return "session", "Claude"
    for tool, pattern in DISCLOSURES:
        if pattern.fullmatch(line):
            return "declaration", tool
    content = CONTENT.fullmatch(line)
    if content and not NEGATIVE.search(content[1]):
        identity = _attributed(content[2], declaration=True)
        if identity and not identity[1]:
            return "declaration", identity[0]
    for kind, pattern in (("coauthor", COAUTHOR), ("review", REVIEW), ("declaration", DECLARATION),
                          ("signoff", SIGNOFF),
                          ("declaration", CHINESE_DECLARATION), ("review", CHINESE_REVIEW)):
        attribution = pattern.fullmatch(line)
        if attribution:
            payload = next(group for group in attribution.groups() if group is not None)
            identity = _attributed(payload, declaration=kind != "coauthor")
            if identity:
                tool, reviewer = identity
                return ("review" if reviewer else kind), tool
    if AI_FLAG.fullmatch(line):
        return "declaration", "AI (unspecified)"
    return None


def committer_credit(name, email):
    """Record an AI committer separately, without assigning authorship."""
    identity = _identity(name, email)
    if identity:
        return "committer", identity[0], _author_line(name, email)
    return None


def _author_line(author_name, author_email):
    return f"{author_name} <{author_email}>".strip() if author_email else author_name.strip()


def detect(message: str, author_name: str, author_email: str) -> list[tuple[str, str, str]]:
    """Return distinct (evidence kind, tool, original line or author identity) tuples."""
    results = []
    identity = _identity(author_name, author_email)
    if identity:
        tool, reviewer = identity
        results.append(("review" if reviewer else "author", tool, _author_line(author_name, author_email)))
    for original, line in _message_lines(message):
        evidence = _evidence(line)
        if evidence:
            results.append((*evidence, original))
    return list(dict.fromkeys(results))


def candidates(message: str, author_name: str, author_email: str) -> list[str]:
    """Return unconfirmed attribution-like lines for manual inspection."""
    results = []
    author = _author_line(author_name, author_email)
    if CANDIDATE_TOOL.search(author) and not _identity(author_name, author_email):
        results.append(author)
    for original, line in _message_lines(message):
        if TAG.match(line) or BRANCH.match(line) or re.search(r"\b(?:thanks gpt|via llm)\b", line, re.I):
            results.append(original)
        if (CANDIDATE_CONTEXT.search(line) or COAUTHOR.fullmatch(line)) and CANDIDATE_TOOL.search(line):
            if not _evidence(line):
                results.append(original)
    return list(dict.fromkeys(results))
