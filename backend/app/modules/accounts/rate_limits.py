"""Rate limits for login and registration.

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


@dataclass
class AccountLimiters:
    login_ip: RateLimiter = field(default_factory=lambda: RateLimiter(*LOGIN_PER_IP))
    login_account: RateLimiter = field(
        default_factory=lambda: RateLimiter(*LOGIN_FAILURES_PER_ACCOUNT)
    )
    register_ip: RateLimiter = field(default_factory=lambda: RateLimiter(*REGISTER_PER_IP))
