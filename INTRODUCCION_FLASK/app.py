import pymysql
pymysql.install_as_MySQLdb()

from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_mysqldb import MySQL
from werkzeug.security import generate_password_hash, check_password_hash

# ==================================================
# CONFIGURACIÓN DE FLASK Y MYSQL
# ==================================================

app = Flask(__name__)
app.config["TEMPLATES_AUTO_RELOAD"] = True

# Conexión a la base de datos MySQL de MAMP
app.config["MYSQL_HOST"] = "127.0.0.1"
app.config["MYSQL_PORT"] = 3306
app.config["MYSQL_USER"] = "root"
app.config["MYSQL_PASSWORD"] = "TuNuevaClaveSegura_42!"
app.config["MYSQL_DB"] = "DBJINJA"

app.secret_key = "mysecretkey"

mysql = MySQL(app)


# ==================================================
# RUTA PRINCIPAL
# ==================================================

@app.route("/")
def home():
    # Si existe una sesión activa, redirigir a su panel correspondiente
    if "id_usuario" in session:
        if session.get("rol") == "Administrador":
            return redirect(url_for("admin"))
        elif session.get("rol") in ("Usuario", "Usuario X"):
            return redirect(url_for("usuario"))

    return render_template("login.html")


# ==================================================
# REGISTRO DE USUARIOS
# ==================================================

@app.route("/registro", methods=["GET", "POST"])
def registro():
    if request.method == "GET":
        return render_template("registro.html")

    # Recuperar los datos del formulario
    nombre = request.form["nombre"].strip()
    apellido_p = request.form["apellido_p"].strip()
    apellido_m = request.form["apellido_m"].strip()
    correo = request.form["correo"].strip().lower()
    password = request.form["password"]

    con = mysql.connection.cursor()

    try:
        # Comprobar si el correo ya está registrado
        con.execute("SELECT id FROM usuarios WHERE correo = %s", (correo,))
        if con.fetchone():
            flash("El correo ya está registrado.", "error")
            if session.get("rol") == "Administrador":
                return redirect(url_for("admin"))
            return redirect(url_for("registro"))

        # Determinar el rol
        if session.get("rol") == "Administrador":
            id_rol = request.form.get("id_rol", 2)
        else:
            id_rol = request.form.get("id_rol", 2)

        # Hash de contraseña (pbkdf2:sha256 es compatible con Python/LibreSSL en macOS)
        password_hash = generate_password_hash(password, method="pbkdf2:sha256")

        # Insertar nuevo usuario
        con.execute("""
            INSERT INTO usuarios (nombre, apellido_p, apellido_m, correo, password_hash, id_rol)
            VALUES (%s, %s, %s, %s, %s, %s)
        """, (nombre, apellido_p, apellido_m, correo, password_hash, id_rol))

        mysql.connection.commit()
        flash("El usuario fue registrado correctamente.", "success")

        if session.get("rol") == "Administrador":
            return redirect(url_for("admin"))
        return redirect(url_for("home"))

    except Exception:
        mysql.connection.rollback()
        app.logger.exception("Error al registrar el usuario.")
        flash("No fue posible registrar al usuario.", "error")
        if session.get("rol") == "Administrador":
            return redirect(url_for("admin"))
        return redirect(url_for("registro"))
    finally:
        con.close()


# ==================================================
# INICIO DE SESIÓN
# ==================================================

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        return redirect(url_for("home"))

    correo = request.form["correo"].strip().lower()
    password = request.form["password"]

    con = mysql.connection.cursor()

    try:
        # Buscar al usuario y obtener su rol
        con.execute("""
            SELECT usuarios.id,
                   usuarios.nombre,
                   usuarios.password_hash,
                   roles.nombre,
                   usuarios.apellido_p
            FROM usuarios
            INNER JOIN roles ON usuarios.id_rol = roles.id
            WHERE usuarios.correo = %s
        """, (correo,))

        usuario_encontrado = con.fetchone()

        if usuario_encontrado and check_password_hash(usuario_encontrado[2], password):
            session.clear()
            session["id_usuario"] = usuario_encontrado[0]
            session["nombre"] = usuario_encontrado[1]
            session["rol"] = usuario_encontrado[3].strip()
            session["apellido_p"] = usuario_encontrado[4]

            flash("Inicio de sesión correcto.", "success")

            # Redirigir según el rol del usuario
            if session["rol"] == "Administrador":
                return redirect(url_for("admin"))
            elif session["rol"] in ("Usuario", "Usuario X"):
                return redirect(url_for("usuario"))
            else:
                return redirect(url_for("home"))

        flash("Correo o contraseña incorrectos.", "error")
        return redirect(url_for("home"))

    finally:
        con.close()


# ==================================================
# PANEL DE ADMINISTRADOR
# ==================================================

@app.route("/admin")
def admin():
    if "id_usuario" not in session:
        return redirect(url_for("home"))

    if session.get("rol") != "Administrador":
        flash("Acceso denegado: solo administradores.", "error")
        return redirect(url_for("usuario"))

    con = mysql.connection.cursor()
    try:
        con.execute("""
            SELECT usuarios.id,
                   usuarios.nombre,
                   usuarios.apellido_p,
                   usuarios.apellido_m,
                   usuarios.correo,
                   roles.nombre
            FROM usuarios
            INNER JOIN roles ON usuarios.id_rol = roles.id
        """)
        conUsuarios = con.fetchall()
    finally:
        con.close()

    return render_template(
        "administrador.html",
        nombre=session.get("nombre"),
        listUsers=conUsuarios
    )


# ==================================================
# ELIMINAR USUARIO O ADMINISTRADOR
# ==================================================

@app.route("/eliminar/<int:id>", methods=["POST"])
def eliminar(id):
    if "id_usuario" not in session:
        return redirect(url_for("home"))

    if session.get("rol") != "Administrador":
        flash("Acceso denegado: solo administradores.", "error")
        return redirect(url_for("usuario"))

    if id == session.get("id_usuario"):
        flash("No puedes eliminar tu propia cuenta mientras tienes la sesión activa.", "error")
        return redirect(url_for("admin"))

    con = mysql.connection.cursor()
    try:
        con.execute("DELETE FROM usuarios WHERE id = %s", (id,))
        mysql.connection.commit()
        flash("Usuario eliminado correctamente.", "success")
    except Exception:
        mysql.connection.rollback()
        app.logger.exception("Error al eliminar el usuario.")
        flash("No fue posible eliminar el usuario.", "error")
    finally:
        con.close()

    return redirect(url_for("admin"))


# ==================================================
# PANEL DE USUARIO Y GESTIÓN DE CALIFICACIONES
# ==================================================

@app.route("/usuario")
@app.route("/usuarios")
def usuario():
    if "id_usuario" not in session:
        return redirect(url_for("home"))

    con = mysql.connection.cursor()
    try:
        con.execute("""
            SELECT id, alumno, matricula, materia, calificacion
            FROM crud_calificaciones.tb_calificaciones
        """)
        conCalificaciones = con.fetchall()
    finally:
        con.close()

    return render_template(
        "usuarios.html",
        nombre=session.get("nombre"),
        listCalificaciones=conCalificaciones
    )


@app.route("/calificaciones/guardar", methods=["POST"])
def guardar_calificacion():
    if "id_usuario" not in session:
        return redirect(url_for("home"))

    alumno = request.form["txtAlumno"].strip()
    matricula = request.form["txtMatricula"].strip()
    materia = request.form["txtMateria"].strip()
    calificacion = request.form["txtCalificacion"].strip()

    con = mysql.connection.cursor()
    try:
        con.execute("""
            INSERT INTO crud_calificaciones.tb_calificaciones (alumno, matricula, materia, calificacion)
            VALUES (%s, %s, %s, %s)
        """, (alumno, matricula, materia, calificacion))
        mysql.connection.commit()
        flash("La calificación fue agregada correctamente.", "success")
    except Exception:
        mysql.connection.rollback()
        app.logger.exception("Error al guardar la calificación.")
        flash("No fue posible guardar la calificación.", "error")
    finally:
        con.close()

    return redirect(url_for("usuario"))


@app.route("/calificaciones/editar/<int:id>")
def editar_calificacion(id):
    if "id_usuario" not in session:
        return redirect(url_for("home"))

    con = mysql.connection.cursor()
    try:
        con.execute("""
            SELECT id, alumno, matricula, materia, calificacion
            FROM crud_calificaciones.tb_calificaciones
            WHERE id = %s
        """, (id,))
        consultarId = con.fetchone()
    finally:
        con.close()

    if not consultarId:
        flash("La calificación solicitada no existe.", "error")
        return redirect(url_for("usuario"))

    return render_template("editarCalificacion.html", Calif=consultarId)


@app.route("/calificaciones/actualizar/<int:id>", methods=["POST"])
def actualizar_calificacion(id):
    if "id_usuario" not in session:
        return redirect(url_for("home"))

    alumno = request.form["txtAlumno"].strip()
    matricula = request.form["txtMatricula"].strip()
    materia = request.form["txtMateria"].strip()
    calificacion = request.form["txtCalificacion"].strip()

    con = mysql.connection.cursor()
    try:
        con.execute("""
            UPDATE crud_calificaciones.tb_calificaciones
            SET alumno = %s, matricula = %s, materia = %s, calificacion = %s
            WHERE id = %s
        """, (alumno, matricula, materia, calificacion, id))
        mysql.connection.commit()
        flash(f"Se actualizó la calificación de {alumno}.", "success")
    except Exception:
        mysql.connection.rollback()
        app.logger.exception("Error al actualizar la calificación.")
        flash("No fue posible actualizar la calificación.", "error")
    finally:
        con.close()

    return redirect(url_for("usuario"))


@app.route("/calificaciones/eliminar/<int:id>", methods=["GET", "POST"])
def eliminar_calificacion(id):
    if "id_usuario" not in session:
        return redirect(url_for("home"))

    con = mysql.connection.cursor()
    if request.method == "POST":
        alumno = request.form.get("txtAlumno", "").strip()
        try:
            con.execute(
                "DELETE FROM crud_calificaciones.tb_calificaciones WHERE id = %s",
                (id,)
            )
            mysql.connection.commit()
            flash(f"Se eliminó la calificación de {alumno}.", "success")
        except Exception:
            mysql.connection.rollback()
            app.logger.exception("Error al eliminar la calificación.")
            flash("No fue posible eliminar la calificación.", "error")
        finally:
            con.close()
        return redirect(url_for("usuario"))

    try:
        con.execute("""
            SELECT id, alumno, matricula, materia, calificacion
            FROM crud_calificaciones.tb_calificaciones
            WHERE id = %s
        """, (id,))
        consultarId = con.fetchone()
    finally:
        con.close()

    if not consultarId:
        flash("La calificación solicitada no existe.", "error")
        return redirect(url_for("usuario"))

    return render_template("eliminarCalificacion.html", Calif=consultarId)


# ==================================================
# CERRAR SESIÓN
# ==================================================

@app.route("/logout")
def logout():
    session.clear()
    flash("Sesión cerrada correctamente.", "success")
    return redirect(url_for("home"))


# ==================================================
# EJECUTAR APLICACIÓN
# ==================================================

if __name__ == "__main__":
    app.run(port=5001, debug=True)