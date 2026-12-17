"""Who may do what. Every API endpoint names one of these actions, and the role check
compares the user's role against this table. It is the single source of truth."""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    COORDINATOR = "coordinator"
    EXPERT = "expert"
    APPROVER = "approver"
    ADMIN = "admin"


class Action(StrEnum):
    # Reading the workspace (letters, questions, documents, drafts, evidence, dashboard)
    WORKSPACE_READ = "workspace.read"
    # Coordinator
    PRODUCT_MANAGE = "product.manage"
    DOCUMENT_UPLOAD = "document.upload"
    LETTER_UPLOAD = "letter.upload"
    QUESTION_EDIT = "question.edit"
    QUESTION_ASSIGN = "question.assign"
    EXPORT_LETTER = "letter.export"
    # Expert
    DRAFT_GENERATE = "draft.generate"
    DRAFT_EDIT = "draft.edit"
    DRAFT_SUBMIT = "draft.submit"
    CONFLICT_RESOLVE = "conflict.resolve"
    # Expert and approver
    COMMENT = "comment.create"
    # Approver
    DRAFT_APPROVE = "draft.approve"
    DRAFT_REJECT = "draft.reject"
    DRAFT_SIGN = "draft.sign"
    # Admin
    USERS_MANAGE = "users.manage"
    AUDIT_READ = "audit.read"


ALL_ROLES = frozenset(Role)

PERMISSIONS: dict[Action, frozenset[Role]] = {
    Action.WORKSPACE_READ: ALL_ROLES,
    Action.PRODUCT_MANAGE: frozenset({Role.COORDINATOR}),
    Action.DOCUMENT_UPLOAD: frozenset({Role.COORDINATOR}),
    Action.LETTER_UPLOAD: frozenset({Role.COORDINATOR}),
    Action.QUESTION_EDIT: frozenset({Role.COORDINATOR}),
    Action.QUESTION_ASSIGN: frozenset({Role.COORDINATOR}),
    Action.EXPORT_LETTER: frozenset({Role.COORDINATOR, Role.APPROVER}),
    Action.DRAFT_GENERATE: frozenset({Role.EXPERT}),
    Action.DRAFT_EDIT: frozenset({Role.EXPERT}),
    Action.DRAFT_SUBMIT: frozenset({Role.EXPERT}),
    Action.CONFLICT_RESOLVE: frozenset({Role.EXPERT, Role.APPROVER}),
    Action.COMMENT: frozenset({Role.EXPERT, Role.APPROVER}),
    Action.DRAFT_APPROVE: frozenset({Role.APPROVER}),
    Action.DRAFT_REJECT: frozenset({Role.APPROVER}),
    Action.DRAFT_SIGN: frozenset({Role.APPROVER}),
    Action.USERS_MANAGE: frozenset({Role.ADMIN}),
    Action.AUDIT_READ: frozenset({Role.ADMIN}),
}


def can(role: Role | str | None, action: Action) -> bool:
    if role is None:
        return False
    try:
        return Role(role) in PERMISSIONS[action]
    except ValueError:
        return False


def allowed_actions(role: Role | str) -> list[str]:
    return sorted(action.value for action in Action if can(role, action))
