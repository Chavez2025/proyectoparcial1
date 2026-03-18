from flask import Flask, render_template
from pymongo.errors import PyMongoError
from pymysql import MySQLError

from src.controllers.link_controller import link_bp
from src.services.link_service import LinkService


def create_app():
	app = Flask(
		__name__,
		template_folder="src/templates",
		static_folder="src/static",
	)
	app.config["SECRET_KEY"] = "dev-secret-key"

	try:
		LinkService.init_mysql_table()
	except MySQLError:
		# La app puede iniciar y mostrar errores controlados al intentar usar BD.
		pass

	app.register_blueprint(link_bp)

	@app.errorhandler(MySQLError)
	def handle_mysql_error(error):
		return render_template("error.html", message=f"Error en MySQL: {error}"), 500

	@app.errorhandler(PyMongoError)
	def handle_mongo_error(error):
		return render_template("error.html", message=f"Error en MongoDB: {error}"), 500

	return app


if __name__ == "__main__":
	application = create_app()
	application.run(debug=True)
