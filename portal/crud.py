"""Small generic list/create/edit/delete screens for simple content models."""
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import ProtectedError, RestrictedError
from django.forms import modelform_factory
from django.shortcuts import redirect
from django.urls import path, reverse
from django.views.generic import CreateView, DeleteView, ListView, UpdateView


class StaffRequiredMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_staff


class CrudContextMixin:
    crud = None  # dict set by crud_urls()

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx.update(self.crud)
        return ctx

    def get_success_url(self):
        return reverse(self.crud["list_url"])


def crud_urls(prefix, model, fields, columns, title, plural, help_text="", widgets=None):
    config = {
        "title": title, "plural": plural, "columns": columns, "help_text": help_text,
        "list_url": f"portal:{prefix}_list", "create_url": f"portal:{prefix}_create",
        "edit_url": f"portal:{prefix}_edit", "delete_url": f"portal:{prefix}_delete",
        "section": prefix,
    }

    class List(StaffRequiredMixin, CrudContextMixin, ListView):
        template_name = "portal/generic_list.html"
        paginate_by = 30

    class Create(StaffRequiredMixin, CrudContextMixin, CreateView):
        template_name = "portal/generic_form.html"

        def form_valid(self, form):
            messages.success(self.request, f"{title} created.")
            return super().form_valid(form)

    class Edit(StaffRequiredMixin, CrudContextMixin, UpdateView):
        template_name = "portal/generic_form.html"

        def form_valid(self, form):
            messages.success(self.request, f"{title} updated.")
            return super().form_valid(form)

    class Delete(StaffRequiredMixin, CrudContextMixin, DeleteView):
        template_name = "portal/generic_confirm_delete.html"

        def form_valid(self, form):
            try:
                response = super().form_valid(form)
            except (ProtectedError, RestrictedError):
                messages.error(self.request, f"This {title.lower()} is in use and can't be deleted. Deactivate it instead.")
                return redirect(self.crud["list_url"])
            messages.success(self.request, f"{title} deleted.")
            return response

    for view in (List, Create, Edit, Delete):
        view.model = model
        view.crud = config
    form_class = modelform_factory(model, fields=fields, widgets=widgets or {})
    for view in (Create, Edit):
        view.form_class = form_class

    return [
        path(f"{prefix}/", List.as_view(), name=f"{prefix}_list"),
        path(f"{prefix}/new/", Create.as_view(), name=f"{prefix}_create"),
        path(f"{prefix}/<int:pk>/edit/", Edit.as_view(), name=f"{prefix}_edit"),
        path(f"{prefix}/<int:pk>/delete/", Delete.as_view(), name=f"{prefix}_delete"),
    ]
