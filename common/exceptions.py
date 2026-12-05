"""Errors shared by transport, storage, and optional integrations."""


class ProtocolError(ValueError):
    """Invalid complete frame; another frame may safely follow."""


class FrameLengthError(ProtocolError):
    """Invalid frame boundary; close the connection after an optional 400."""


class MailError(Exception):
    """A safe, public error message and protocol response code."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = int(code)
        self.message = message
