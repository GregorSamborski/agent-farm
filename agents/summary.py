from .common import Output, generate


class Summary(Output):
    summary: str


def run(text):
    return generate(
        Summary, "Summarise the text in one sentence in its original language.", text
    ).model_dump()
