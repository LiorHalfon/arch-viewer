"""What every extractor raises when a code base cannot be read."""


class ExtractionError(Exception):
    """The project's imports cannot be read; the message is one sentence for the user."""


class SeveralFound(ExtractionError):
    """The repo has more than one package to read, and none was named."""
