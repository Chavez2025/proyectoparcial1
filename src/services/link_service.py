import re
import secrets
from urllib.parse import urlparse

from pymongo.errors import PyMongoError
from pymysql import MySQLError

from src.config.mongo_connection import get_mongo_connection
from src.config.mysql_connection import get_mysql_connection


class ValidationError(Exception):
    pass


class LinkService:
    MYSQL_TABLE = "short_links"
    MONGO_COLLECTION = "link_metadata"

    @staticmethod
    def init_mysql_table():
        query = """
        CREATE TABLE IF NOT EXISTS short_links (
            id INT AUTO_INCREMENT PRIMARY KEY,
            original_url VARCHAR(2048) NOT NULL,
            short_code VARCHAR(20) NOT NULL UNIQUE,
            short_url VARCHAR(255) NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """

        connection = get_mysql_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute(query)
            connection.commit()
        finally:
            connection.close()

    @staticmethod
    def validate_input(original_url, image_url, description):
        if not original_url or not image_url or not description:
            raise ValidationError("Todos los campos son obligatorios.")

        if not LinkService._is_valid_url(original_url):
            raise ValidationError("La URL original no tiene un formato valido.")

        if not LinkService._is_valid_url(image_url):
            raise ValidationError("La URL de la imagen no tiene un formato valido.")

        if len(description.strip()) < 5:
            raise ValidationError("La descripcion debe tener al menos 5 caracteres.")

    @staticmethod
    def _is_valid_url(url):
        try:
            parsed = urlparse(url)
            return parsed.scheme in {"http", "https"} and bool(parsed.netloc)
        except ValueError:
            return False

    @staticmethod
    def _generate_code(length=6):
        alphabet = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        return "".join(secrets.choice(alphabet) for _ in range(length))

    @staticmethod
    def _generate_unique_code():
        for _ in range(10):
            code = LinkService._generate_code()
            if not LinkService._short_code_exists(code):
                return code
        raise ValidationError("No se pudo generar un codigo unico. Intenta nuevamente.")

    @staticmethod
    def _short_code_exists(short_code):
        connection = get_mysql_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT id FROM {LinkService.MYSQL_TABLE} WHERE short_code = %s",
                    (short_code,),
                )
                return cursor.fetchone() is not None
        finally:
            connection.close()

    @staticmethod
    def _get_link_by_original_url(original_url):
        connection = get_mysql_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT id, original_url, short_code, short_url
                    FROM {LinkService.MYSQL_TABLE}
                    WHERE original_url = %s
                    LIMIT 1
                    """,
                    (original_url,),
                )
                return cursor.fetchone()
        finally:
            connection.close()

    @staticmethod
    def create_short_link(original_url, image_url, description, base_url):
        LinkService.validate_input(original_url, image_url, description)

        existing_link = LinkService._get_link_by_original_url(original_url)
        if existing_link:
            return {
                "id": existing_link["id"],
                "original_url": existing_link["original_url"],
                "short_code": existing_link["short_code"],
                "short_url": existing_link["short_url"],
                "image_url": image_url,
                "description": description.strip(),
                "already_exists": True,
            }

        short_code = LinkService._generate_unique_code()
        short_url = f"{base_url.rstrip('/')}/{short_code}"

        mysql_connection = get_mysql_connection()
        mongo_db = get_mongo_connection()
        inserted_mysql_id = None

        try:
            with mysql_connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    INSERT INTO {LinkService.MYSQL_TABLE} (original_url, short_code, short_url)
                    VALUES (%s, %s, %s)
                    """,
                    (original_url, short_code, short_url),
                )
                inserted_mysql_id = cursor.lastrowid

            mysql_connection.commit()

            mongo_db[LinkService.MONGO_COLLECTION].insert_one(
                {
                    "short_code": short_code,
                    "image_url": image_url,
                    "description": description.strip(),
                }
            )

            return {
                "original_url": original_url,
                "short_code": short_code,
                "short_url": short_url,
                "image_url": image_url,
                "description": description.strip(),
                "already_exists": False,
            }
        except MySQLError:
            mysql_connection.rollback()
            raise
        except PyMongoError:
            # Si Mongo falla, eliminamos el registro de MySQL para evitar datos huerfanos.
            if inserted_mysql_id is not None:
                with mysql_connection.cursor() as cursor:
                    cursor.execute(
                        f"DELETE FROM {LinkService.MYSQL_TABLE} WHERE id = %s",
                        (inserted_mysql_id,),
                    )
                mysql_connection.commit()
            raise
        finally:
            mysql_connection.close()

    @staticmethod
    def get_all_links():
        mysql_connection = get_mysql_connection()
        mongo_db = get_mongo_connection()

        try:
            with mysql_connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT id, original_url, short_code, short_url
                    FROM {LinkService.MYSQL_TABLE}
                    ORDER BY id DESC
                    """
                )
                links = cursor.fetchall()

            metadata_list = list(
                mongo_db[LinkService.MONGO_COLLECTION].find(
                    {},
                    {"_id": 0, "short_code": 1, "image_url": 1, "description": 1},
                )
            )
            metadata_by_code = {item["short_code"]: item for item in metadata_list}

            for link in links:
                metadata = metadata_by_code.get(link["short_code"], {})
                link["image_url"] = metadata.get("image_url", "")
                link["description"] = metadata.get("description", "")

            return links
        finally:
            mysql_connection.close()

    @staticmethod
    def get_original_url(short_code):
        if not re.match(r"^[a-zA-Z0-9]{6}$", short_code):
            return None

        connection = get_mysql_connection()
        try:
            with connection.cursor() as cursor:
                cursor.execute(
                    f"SELECT original_url FROM {LinkService.MYSQL_TABLE} WHERE short_code = %s",
                    (short_code,),
                )
                result = cursor.fetchone()
                if not result:
                    return None
                return result["original_url"]
        finally:
            connection.close()
