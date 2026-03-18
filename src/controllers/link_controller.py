from flask import Blueprint, flash, redirect, render_template, request, url_for

from src.services.link_service import LinkService, ValidationError


link_bp = Blueprint("link", __name__)


@link_bp.route("/", methods=["GET"])
def home():
    return render_template("index.html")


@link_bp.route("/shorten", methods=["POST"])
def shorten_link():
    original_url = request.form.get("original_url", "").strip()
    image_url = request.form.get("image_url", "").strip()
    description = request.form.get("description", "").strip()

    try:
        result = LinkService.create_short_link(
            original_url=original_url,
            image_url=image_url,
            description=description,
            base_url=request.host_url,
        )
        if result.get("already_exists"):
            flash(
                f"El enlace ya estaba registrado. Se reutiliza el enlace corto existente: {result['short_url']}",
                "info",
            )
        else:
            flash(f"Enlace acortado correctamente: {result['short_url']}", "success")
    except ValidationError as error:
        flash(str(error), "danger")
    except Exception as error:
        flash(f"No se pudo guardar el enlace: {error}", "danger")

    return redirect(url_for("link.home"))


@link_bp.route("/enlaces", methods=["GET"])
def list_links():
    links = LinkService.get_all_links()
    return render_template("links.html", links=links)


@link_bp.route("/<short_code>", methods=["GET"])
def redirect_short_link(short_code):
    original_url = LinkService.get_original_url(short_code)
    if not original_url:
        flash("El enlace corto no existe.", "warning")
        return redirect(url_for("link.home"))

    return redirect(original_url)
