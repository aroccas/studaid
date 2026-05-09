from jinja2 import Environment, FileSystemLoader
from markdown_it import MarkdownIt
from app.config import get_settings

_settings = get_settings()
_md = MarkdownIt().enable("table")

def render_markdown(text: str) -> str:
    return _md.render(text)


jinja_env = Environment(
    loader=FileSystemLoader("app/templates"),
    autoescape=True,
)
jinja_env.globals["config"] = _settings
jinja_env.filters["markdown"] = render_markdown


def render_template(template_name: str, context: dict) -> str:
    template = jinja_env.get_template(template_name)
    return template.render(context)
