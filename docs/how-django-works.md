# How a page request flows through Django

Use this as a map whenever you add or debug a page. Every page in this
project follows the same path.

## The path of a request

1. **Browser** asks for an address, e.g. `/`.
2. **`config/urls.py`**: the front door. Decides which app handles the
   address (via `include(...)`).
3. **`<app>/urls.py`**: decides which view handles the exact address.
4. **`<app>/views.py`**: a Python function. Gathers data, then calls
   `render(request, "template.html", context)`.
5. **Template lookup**: Django finds the template in `templates/` (shared)
   or `<app>/templates/<app>/` (app-specific). The app must be listed in
   `INSTALLED_APPS`.
6. **Template inheritance**: a page template starts with
   `{% extends "base.html" %}` and fills the blocks defined there.
7. **Static files** (CSS, images) are fetched by the browser in separate
   requests, found via `STATICFILES_DIRS`.
8. **Browser** displays the result.

## What each file is responsible for

| File | Question it answers |
|---|---|
| `config/settings.py` | Which apps exist? Where are templates and static files? |
| `config/urls.py` | Which app handles this address? |
| `<app>/urls.py` | Which view handles exactly this address? |
| `<app>/views.py` | What should happen, and which template is shown? |
| `<app>/models.py` | What data exists, and how is it stored? |
| `templates/base.html` | What is shared by every page? |
| `<app>/templates/...` | What is unique to this page? |

## Checklist: adding a new page

1. Write the view in `<app>/views.py`.
2. Add a `path(...)` with a `name=` in `<app>/urls.py`.
3. Make sure the app's urls are included in `config/urls.py`.
4. Create the template, starting with `{% extends "base.html" %}`.
5. Link to it with `{% url 'app_name:route_name' %}`.
6. Add a test in `tests/` that loads the page and checks the status code.

## Common errors and what they mean

| Error | Which step failed |
|---|---|
| `TemplateDoesNotExist` | Step 5: template name wrong, wrong folder, or app not in `INSTALLED_APPS` |
| 404 Not Found | Steps 2 or 3: no matching `path(...)` |
| `NoReverseMatch` | A `{% url %}` uses a route name that doesn't exist |
| Page works but has no styling | Step 7: static files not found |