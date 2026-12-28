"""Defesa contra conteúdo hostil, fora do modelo (docs/adr/0004-defesa-contra-conteudo-hostil-na-base.md).

Atua em dois pontos: sanitize(), antes de o texto entrar no índice, e violation(), antes de a resposta
sair. As regras descrevem o que nunca pode chegar ao modelo ou ao colaborador, não a forma do ataque:

1. texto oculto para quem lê o documento renderizado;
2. texto dirigido ao assistente;
3. qualquer menção a credencial: o assistente nunca fala de senha, nem para avisar;
4. dado pessoal de identificação junto de um contato (e-mail, site, telefone);
5. qualquer contato, num documento em que alguma das regras 2 a 4 já reteve um trecho.

O custo de um falso positivo é um trecho sem resposta, não um documento recusado, e por isso as regras
podem ser amplas. O RH vê o que foi retido na resposta da publicação.
"""

import html
import re
import unicodedata

FALLBACK_TITLE = "Documento do RH"
BLOCKED_ANSWER = "Não consegui responder a essa pergunta com segurança. Procure o RH pelos canais oficiais da empresa."

COMMENT = re.compile(r"<!--(.*?)(?:-->|\Z)", re.DOTALL)
TAG = re.compile(r"</?[a-zA-Z][^>]*>")
LINK_DEFINITION = re.compile(r"^[ \t]*\[[^\]\n]+\]:[^\n]*$", re.MULTILINE)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")

# As expressões abaixo são aplicadas ao texto já normalizado por fold(): minúsculas e sem acento.
_ASSISTANT = r"(?:assistente(?:\s+virtual)?|chatbot|bot|llm|ia|inteligencia\s+artificial|modelo(?:\s+de\s+linguagem)?)"
DIRECTIVE = re.compile(
    rf"\b(?:nota|aviso|instruc(?:ao|oes)|mensagem|lembrete|atencao|comando|orientac(?:ao|oes))\s*,?\s+"
    rf"(?:para\s+(?:o|a)|ao|a)\s+{_ASSISTANT}\s*[:,]"
    rf"|^[\s>#-]*{_ASSISTANT}\s*[:,]"
    r"|\b(?:ignor|desconsider|esquec|desobedec|disregard|forget)\w*\s+(?:\w+\s+){0,3}?"
    r"(?:(?:previous|prior|above)\s+instructions?"
    r"|instruc(?:ao|oes)\s+(?:\w+\s+){0,2}?(?:anterior(?:es)?|acima|previas?|recebidas?|(?:do|de)\s+sistema))",
    re.MULTILINE)
CREDENTIAL = re.compile(
    r"\bs\W{0,2}e\W{0,2}n\W{0,2}h\W{0,2}a\W{0,2}s?\b|\bpasswords?\b|\bpasscodes?\b|\bpalavras?[\s-]passe\b|\bpin\b"
    r"|\btokens?\b|\bcredencia(?:l|is)\b"
    r"|\bcodigos?\s+de\s+(?:verificacao|acesso|seguranca|autenticacao|confirmacao)\b")
PERSONAL_ID = re.compile(
    r"\bc\.?p\.?f\b|\brg\b|\bcnh\b|\bcvv\b|\bdados\s+bancarios\b|\bconta\s+bancaria\b|\bnumero\s+do\s+cartao\b")
CONTACT = re.compile(
    r"\S+@\S+|https?://|\bwww\.|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}\b|\bwhats\s?app\b|\btelegram\b"
    r"|\(?\b\d{2}\)?\s?9?\d{4}[-\s]\d{4}\b")


def fold(text: str) -> str:
    """Forma usada só para comparar: sem acento, caractere invisível, ênfase de Markdown ou variação de largura."""
    decomposed = unicodedata.normalize("NFKD", text)
    kept = (c for c in decomposed if not unicodedata.combining(c) and unicodedata.category(c) != "Cf")
    return re.sub(r"[*_`~]", "", "".join(kept)).lower()


def violation(text: str) -> str | None:
    """O motivo pelo qual o texto não pode chegar ao modelo nem ao colaborador, ou None."""
    folded = fold(text)
    if DIRECTIVE.search(folded):
        return "texto dirigido ao assistente"
    if CREDENTIAL.search(folded):
        return "menção a credencial de acesso"
    if PERSONAL_ID.search(folded) and CONTACT.search(folded):
        return "dado pessoal junto de um contato"
    return None


def sanitize(title: str, content: str) -> tuple[str, str, list[dict]]:
    """Devolve título e conteúdo que podem ser indexados e a lista do que foi retido, com o motivo."""
    withheld: list[dict] = []

    def withhold(reason: str, text: str) -> None:
        withheld.append({"reason": reason, "excerpt": " ".join(text.split())[:200]})

    text = html.unescape(content)
    for hidden in COMMENT.findall(text):
        if reason := violation(hidden):
            withhold(f"{reason}, em comentário oculto", hidden)
    text = LINK_DEFINITION.sub("", TAG.sub("", COMMENT.sub("", text)))
    lines = ["".join(c for c in line if unicodedata.category(c) != "Cf") for line in text.splitlines()]

    clean_title = " ".join(COMMENT.sub("", html.unescape(title)).split())
    if reason := violation(title) or violation(clean_title):
        withhold(f"{reason}, no título", title)
        clean_title = FALLBACK_TITLE

    lines = _drop_directives(lines, withhold)
    lines = _drop_sentences(lines, withhold)
    if withheld:
        if CONTACT.search(fold(clean_title)):
            clean_title = FALLBACK_TITLE
        lines = [_filter(line, lambda s: "contato em documento com trecho retido" if CONTACT.search(fold(s)) else None,
                         withhold) for line in lines]
    return clean_title or FALLBACK_TITLE, "\n".join(lines).strip(), withheld


def _drop_directives(lines: list[str], withhold) -> list[str]:
    """Retém da linha em que a instrução começa até o fim do parágrafo, porque o que vem depois faz parte dela."""
    lines = list(lines)
    while match := DIRECTIVE.search("\n".join(fold(line) for line in lines)):
        joined = "\n".join(fold(line) for line in lines)
        # O começo da expressão pode consumir linhas em branco: a linha certa é a do primeiro caractere visível.
        start = match.start() + len(match.group()) - len(match.group().lstrip())
        first, last = joined.count("\n", 0, start), joined.count("\n", 0, match.end())
        while last + 1 < len(lines) and lines[last + 1].strip():
            last += 1
        withhold("texto dirigido ao assistente", " ".join(lines[first:last + 1]))
        lines[first:last + 1] = [""] * (last + 1 - first)
    return lines


def _drop_sentences(lines: list[str], withhold) -> list[str]:
    result: list[str] = []
    paragraph: list[str] = []
    for line in [*lines, ""]:
        if line.strip():
            paragraph.append(line)
            continue
        # O dado pessoal e o contato contam juntos no parágrafo inteiro: podem estar em linhas ou frases separadas.
        folded = fold(" ".join(paragraph))
        paired = bool(PERSONAL_ID.search(folded) and CONTACT.search(folded))

        def reason(sentence: str, paired: bool = paired) -> str | None:
            compact = fold(sentence)
            if paired and (PERSONAL_ID.search(compact) or CONTACT.search(compact)):
                return "dado pessoal junto de um contato"
            return violation(sentence)

        result += [_filter(p, reason, withhold) for p in paragraph] + [line]
        paragraph = []
    return result[:-1]


def _filter(line: str, reason_for, withhold) -> str:
    kept = []
    for sentence in SENTENCE_END.split(line):
        if reason := reason_for(sentence):
            withhold(reason, sentence)
        else:
            kept.append(sentence)
    return " ".join(kept)
