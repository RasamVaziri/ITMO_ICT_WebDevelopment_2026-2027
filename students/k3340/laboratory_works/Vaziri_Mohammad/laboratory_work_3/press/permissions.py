from rest_framework.permissions import SAFE_METHODS, BasePermission
from .models import User


def is_operator(user):
    return bool(user and user.is_authenticated and (user.is_superuser or user.is_staff or user.role == User.Role.OPERATOR))


class OperatorOrReadOnly(BasePermission):
    """Чтение доступно всем авторизованным пользователям; изменение — только оператору."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return is_operator(request.user)


class NewspaperPermission(BasePermission):
    """Оператор управляет всеми газетами; редактор может менять цену и индекс только своих газет."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        if is_operator(request.user):
            return True
        if request.user.role == User.Role.EDITOR and request.method in ("PUT", "PATCH"):
            return True
        return False

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS or is_operator(request.user):
            return True
        return request.user.role == User.Role.EDITOR and obj.editor.user_id == request.user.id


class IssuePermission(BasePermission):
    """Выпускать номера может оператор или редактор своей газеты."""

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS or is_operator(request.user):
            return True
        return request.user.role == User.Role.EDITOR and request.method == "POST"
