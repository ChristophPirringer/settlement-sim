# Security checklist

Rules for every page and form in this project. Review them before adding a feature.

1. **Database access only through the ORM.** Never build SQL from text.
2. **Never use `|safe` or `mark_safe` on user input.** Templates escape it automatically.
3. **Every POST form contains `{% csrf_token %}`.**
4. **Changing data needs POST.** GET requests only read.
5. **Lookups of user data include the owner:**
   `get_object_or_404(Model, pk=pk, owner=request.user)`. Strangers get a 404.
6. **Forms list their fields explicitly** (`Meta.fields`). Never `"__all__"`.
   The owner and other server-side values are set in code, not taken from the form.
7. **The server validates everything.** Browser limits (sliders, min/max) are
   a convenience only.
8. **Clean text input:** trim, collapse whitespace, reject control characters,
   normalize Unicode, and do not force capitalization.
9. **Every new rule gets a test** that tries to break it.

## To do before deployment
- `DEBUG = False`, a real `ALLOWED_HOSTS`, HTTPS only.
- Secure cookie settings (`SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`).
- A database constraint for case-insensitive unique settlement names per owner.
- Rate limiting for login attempts.