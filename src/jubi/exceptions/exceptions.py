class JobWriteError(Exception):
    """Raised when a job cant be written"""

    pass


class JobValidationError(Exception):
    """Raised when a job is formatted incorrectly"""

    pass


class NotificationError(Exception):
    """Raise when a notification fails"""


class ResumeUploadError(Exception):
    """Raise when uploading fails"""


class ResumeAccessError(Exception):
    """Raise when access fails"""


class JobDescriptionError(Exception):
    """Raise when no job descript"""


class JobRetrievalError(Exception):
    """Raise when no job"""

    pass


class JobDeletionError(Exception):
    """Raise when no job"""

    pass


class JobUpdateError(Exception):
    """Raise when no job"""

    pass


class JubiAuthenticationError(Exception):
    """Raises when authentication failure"""


class UserAlreadyExistsError(JubiAuthenticationError):
    """Raises when a user already exists"""


class UserDoesntExistError(JubiAuthenticationError):
    """Raises when a user does not exist"""


class WrongPasswordError(JubiAuthenticationError):
    """Raises when a user does not exist"""


class UnauthorizedUserError(JubiAuthenticationError):
    """Raise when not user"""
