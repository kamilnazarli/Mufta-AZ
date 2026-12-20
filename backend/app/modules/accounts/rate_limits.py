"""Rate limits for login, registration, password reset and email verification.

Proposed values (adjustable): they slow password guessing without getting in
the way of normal use.
"""

from dataclasses import dataclass, field

from app.core.rate_limit import RateLimiter

# Any login attempt from one IP address.
LOGIN_PER_IP = (20, 5 * 60)
# Failed logins for one email; a successful login clears the count.
LOGIN_FAILURES_PER_ACCOUNT = (10, 15 * 60)
# Registrations from one IP address.
REGISTER_PER_IP = (10, 60 * 60)

# Password reset emails for one address. Over the limit the request is
# answered as usual but no email is sent, so the limit reveals nothing.
RESET_EMAILS_PER_ACCOUNT = (3, 60 * 60)
# Password reset requests from one IP address.
RESET_REQUESTS_PER_IP = (10, 60 * 60)
# Verification emails one logged-in user can ask for.
VERIFICATION_EMAILS_PER_USER = (3, 60 * 60)
# New confirmation links asked for without logging in: per address (over the
# limit nothing is sent, the answer is the same) and per IP address.
VERIFICATION_EMAILS_PER_ACCOUNT = (3, 60 * 60)
VERIFICATION_REQUESTS_PER_IP = (10, 60 * 60)
# Attempts to use a reset or verification token from one IP address.
TOKEN_ATTEMPTS_PER_IP = (20, 15 * 60)


@dataclass
class AccountLimiters:
    login_ip: RateLimiter = field(default_factory=lambda: RateLimiter(*LOGIN_PER_IP))
    login_account: RateLimiter = field(
        default_factory=lambda: RateLimiter(*LOGIN_FAILURES_PER_ACCOUNT)
    )
    register_ip: RateLimiter = field(default_factory=lambda: RateLimiter(*REGISTER_PER_IP))
    reset_account: RateLimiter = field(
        default_factory=lambda: RateLimiter(*RESET_EMAILS_PER_ACCOUNT)
    )
    reset_ip: RateLimiter = field(default_factory=lambda: RateLimiter(*RESET_REQUESTS_PER_IP))
    verification_user: RateLimiter = field(
        default_factory=lambda: RateLimiter(*VERIFICATION_EMAILS_PER_USER)
    )
    verification_account: RateLimiter = field(
        default_factory=lambda: RateLimiter(*VERIFICATION_EMAILS_PER_ACCOUNT)
    )
    verification_ip: RateLimiter = field(
        default_factory=lambda: RateLimiter(*VERIFICATION_REQUESTS_PER_IP)
    )
    token_ip: RateLimiter = field(default_factory=lambda: RateLimiter(*TOKEN_ATTEMPTS_PER_IP))
