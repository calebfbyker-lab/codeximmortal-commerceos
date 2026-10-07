from dataclasses import dataclass, asdict
from enum import Enum

class Decision(str, Enum):
    DENY = "deny"
    APPROVAL = "owner_approval_required"
    SIMULATE = "simulate_automatic"

@dataclass(frozen=True)
class Policy:
    version: int = 1
    automation_enabled: bool = False
    per_transaction_minor: int = 10000
    daily_minor: int = 50000
    reserve_minor: int = 100000
    recipients: tuple[str, ...] = ()
    assets: tuple[str, ...] = ("USDC",)
    chains: tuple[int, ...] = (84532,)

    def validate(self):
        values = (self.version, self.per_transaction_minor, self.daily_minor, self.reserve_minor)
        if any(type(v) is not int or v < 0 for v in values) or self.version < 1:
            raise ValueError("invalid policy amounts/version")
        if self.per_transaction_minor > self.daily_minor:
            raise ValueError("transaction cap exceeds daily cap")
        if type(self.automation_enabled) is not bool:
            raise ValueError("invalid enabled flag")
        if not self.assets or not self.chains:
            raise ValueError("empty asset/chain scope")

@dataclass(frozen=True)
class Action:
    kind: str
    amount_minor: int = 0
    recipient: str = ""
    asset: str = "USDC"
    chain_id: int = 84532

FINANCIAL = {"vendor_payment", "treasury_sweep", "conversion"}
OWNER_ONLY = {"payout", "refund", "change_signers", "change_permissions"}
INTERNAL = {"reconcile", "draft_listing", "prepare_delivery"}

def evaluate(policy: Policy, action: Action, *, balance_minor: int, spent_minor: int, frozen: bool):
    policy.validate()
    if type(action.amount_minor) is not int or action.amount_minor < 0:
        return Decision.DENY, "invalid amount"
    if action.kind in INTERNAL:
        return Decision.SIMULATE, "internal operation only"
    if frozen:
        return Decision.DENY, "execution frozen"
    if action.kind in OWNER_ONLY:
        return Decision.APPROVAL, "owner-only operation"
    if action.kind not in FINANCIAL:
        return Decision.DENY, "unknown operation"
    if action.asset not in policy.assets or action.chain_id not in policy.chains:
        return Decision.DENY, "asset or chain outside scope"
    if not policy.automation_enabled:
        return Decision.APPROVAL, "automation disabled"
    if action.recipient not in policy.recipients:
        return Decision.APPROVAL, "recipient not allowlisted"
    if action.amount_minor <= 0:
        return Decision.DENY, "positive amount required"
    if action.amount_minor > policy.per_transaction_minor or spent_minor + action.amount_minor > policy.daily_minor:
        return Decision.APPROVAL, "cap exceeded"
    if balance_minor - action.amount_minor < policy.reserve_minor:
        return Decision.DENY, "reserve would be breached"
    return Decision.SIMULATE, "inside simulation envelope; live execution disabled"

def distributable(receipts: int, expenses: int, obligations: int, reserve: int):
    if any(type(x) is not int or x < 0 for x in (receipts, expenses, obligations, reserve)):
        raise ValueError("nonnegative integer amounts required")
    return max(0, receipts - expenses - obligations - reserve)
