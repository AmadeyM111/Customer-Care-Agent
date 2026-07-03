import re

sources_start_word = "ИСТОЧНИКИ"
non_word_in_start = re.compile(r"^[\W\d]+")


def extract_sources(text: str) -> tuple[str, list[str]]:
    sources = []
    fixed_text = text[:]

    if sources_start_word.lower() in text.lower():
        sources_pos = text.lower().rfind(sources_start_word.lower())
        fixed_text = text[:sources_pos]
        sources_text = text[sources_pos + len(sources_start_word) :].strip()
        new_sources = sources_text.split("\n")
        for source in new_sources:
            if source:
                new_source = re.sub(non_word_in_start, "", source).strip()
                if new_source:
                    sources.append(new_source)

    return fixed_text, sources
