"""Text of the account emails, in the user's language (Azerbaijani or English).

Plain text only. Links carry the token after "#", so it never reaches a
server or proxy log; the web client reads it and removes it from the
address bar.
"""

from dataclasses import dataclass

from app.core.email import OutgoingEmail
from app.modules.accounts.domain import Language, TokenPurpose

_PATHS = {
    TokenPurpose.PASSWORD_RESET: "/reset-password",
    TokenPurpose.EMAIL_VERIFICATION: "/verify-email",
}


@dataclass(frozen=True)
class _Template:
    subject: str
    body: str  # placeholders: {name}, {link}


_TEMPLATES: dict[tuple[TokenPurpose, Language], _Template] = {
    (TokenPurpose.PASSWORD_RESET, Language.EN): _Template(
        subject="Reset your Mufta.az password",
        body=(
            "Hello {name},\n\n"
            "We received a request to reset the password of your Mufta.az account. "
            "Open this link to choose a new password:\n\n"
            "{link}\n\n"
            "The link works once and expires in 1 hour. If you did not ask for this, "
            "ignore this email: your password stays the same.\n\n"
            "Mufta.az"
        ),
    ),
    (TokenPurpose.PASSWORD_RESET, Language.AZ): _Template(
        subject="Mufta.az şifrənizi yeniləyin",
        body=(
            "Salam, {name}.\n\n"
            "Mufta.az hesabınızın şifrəsini yeniləmək üçün sorğu aldıq. "
            "Yeni şifrə seçmək üçün bu linki açın:\n\n"
            "{link}\n\n"
            "Link bir dəfə işləyir və 1 saat ərzində etibarlıdır. Bu sorğunu siz "
            "göndərməmisinizsə, bu məktubu nəzərə almayın: şifrəniz dəyişməyəcək.\n\n"
            "Mufta.az"
        ),
    ),
    (TokenPurpose.EMAIL_VERIFICATION, Language.EN): _Template(
        subject="Confirm your email for Mufta.az",
        body=(
            "Hello {name},\n\n"
            "Open this link to confirm that this is your email address:\n\n"
            "{link}\n\n"
            "The link expires in 24 hours. If you did not create a Mufta.az account, "
            "ignore this email.\n\n"
            "Mufta.az"
        ),
    ),
    (TokenPurpose.EMAIL_VERIFICATION, Language.AZ): _Template(
        subject="Mufta.az üçün e-poçtunuzu təsdiqləyin",
        body=(
            "Salam, {name}.\n\n"
            "Bu e-poçt ünvanının sizə aid olduğunu təsdiqləmək üçün linki açın:\n\n"
            "{link}\n\n"
            "Link 24 saat ərzində etibarlıdır. Mufta.az hesabı yaratmamısınızsa, "
            "bu məktubu nəzərə almayın.\n\n"
            "Mufta.az"
        ),
    ),
}


def token_link(frontend_base_url: str, purpose: TokenPurpose, token: str) -> str:
    return f"{frontend_base_url.rstrip('/')}{_PATHS[purpose]}#token={token}"


def compose(
    *,
    purpose: TokenPurpose,
    language: Language,
    to: str,
    name: str,
    token: str,
    frontend_base_url: str,
) -> OutgoingEmail:
    template = _TEMPLATES[(purpose, language)]
    link = token_link(frontend_base_url, purpose, token)
    return OutgoingEmail(
        to=to,
        subject=template.subject,
        text=template.body.format(name=name, link=link),
        kind=purpose.value,
    )
