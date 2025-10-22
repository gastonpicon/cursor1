from flask import Flask, render_template, request, redirect, url_for, flash, Response
from flask_sqlalchemy import SQLAlchemy
from flask_wtf import FlaskForm
from wtforms import StringField, FieldList, FormField, SubmitField, Form
from wtforms.validators import DataRequired, Length
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-key')
app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'sqlite:///employees.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db = SQLAlchemy(app)


# Models
class Employee(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), nullable=False, unique=True)
    position = db.Column(db.String(120), nullable=False)
    functions = db.relationship('Function', backref='employee', cascade='all, delete-orphan', lazy=True)


class Function(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    employee_id = db.Column(db.Integer, db.ForeignKey('employee.id'), nullable=False)


# Forms
class FunctionForm(Form):
    # Nested forms inside FormField should not have CSRF
    name = StringField('Función', validators=[DataRequired(), Length(max=120)])


class EmployeeForm(FlaskForm):
    name = StringField('Nombre', validators=[DataRequired(), Length(max=120)])
    email = StringField('Email', validators=[DataRequired(), Length(max=120)])
    position = StringField('Cargo', validators=[DataRequired(), Length(max=120)])
    functions = FieldList(FormField(FunctionForm), min_entries=1)
    submit = SubmitField('Guardar')


class DeleteForm(FlaskForm):
    submit = SubmitField('Eliminar')


# Routes
@app.route('/')
def index():
    employees = Employee.query.order_by(Employee.id.desc()).all()
    delete_form = DeleteForm()
    return render_template('index.html', employees=employees, delete_form=delete_form)


@app.route('/empleados/nuevo', methods=['GET', 'POST'])
def create_employee():
    form = EmployeeForm()

    if request.method == 'POST' and form.validate_on_submit():
        employee = Employee(name=form.name.data, email=form.email.data, position=form.position.data)
        for func_form in form.functions.entries:
            if func_form.form.name.data.strip():
                employee.functions.append(Function(name=func_form.form.name.data.strip()))

        db.session.add(employee)
        try:
            db.session.commit()
            flash('Empleado creado correctamente', 'success')
            return redirect(url_for('index'))
        except Exception as exc:
            db.session.rollback()
            flash('Error al guardar: ' + str(exc), 'danger')

    # En GET o en caso de validación fallida, aseguramos al menos una fila
    if not form.functions.entries:
        form.functions.append_entry()

    return render_template('create_employee.html', form=form)


@app.route('/empleados/<int:employee_id>')
def view_employee(employee_id: int):
    employee = Employee.query.get_or_404(employee_id)
    delete_form = DeleteForm()
    return render_template('view_employee.html', employee=employee, delete_form=delete_form)


@app.route('/init-db')
def init_db():
    db.create_all()
    return 'DB inicializada'


@app.route('/empleados/<int:employee_id>/editar', methods=['GET', 'POST'])
def edit_employee(employee_id: int):
    employee = Employee.query.get_or_404(employee_id)
    form = EmployeeForm(obj=employee)

    if request.method == 'GET':
        # Populate function entries from DB
        form.functions.min_entries = 0
        # Clear any auto-added entries
        while len(form.functions.entries) > 0:
            form.functions.pop_entry()
        if employee.functions:
            for f in employee.functions:
                form.functions.append_entry({'name': f.name})
        else:
            form.functions.append_entry()

    if request.method == 'POST' and form.validate_on_submit():
        employee.name = form.name.data
        employee.email = form.email.data
        employee.position = form.position.data

        # Replace functions
        employee.functions.clear()
        for func_form in form.functions.entries:
            value = (func_form.form.name.data or '').strip()
            if value:
                employee.functions.append(Function(name=value))

        try:
            db.session.commit()
            flash('Empleado actualizado correctamente', 'success')
            return redirect(url_for('view_employee', employee_id=employee.id))
        except Exception as exc:
            db.session.rollback()
            flash('Error al actualizar: ' + str(exc), 'danger')

    return render_template('edit_employee.html', form=form, employee=employee)


@app.route('/empleados/<int:employee_id>/eliminar', methods=['POST'])
def delete_employee(employee_id: int):
    form = DeleteForm()
    if form.validate_on_submit():
        employee = Employee.query.get_or_404(employee_id)
        try:
            db.session.delete(employee)
            db.session.commit()
            flash('Empleado eliminado', 'success')
        except Exception as exc:
            db.session.rollback()
            flash('No se pudo eliminar: ' + str(exc), 'danger')
    else:
        flash('Solicitud inválida', 'danger')
    return redirect(url_for('index'))


@app.route('/export.csv')
def export_csv():
    import csv
    import io
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(['id', 'nombre', 'email', 'cargo', 'funciones'])
    for emp in Employee.query.order_by(Employee.id.asc()).all():
        funcs = ' | '.join(f.name for f in emp.functions)
        writer.writerow([emp.id, emp.name, emp.email, emp.position, funcs])
    csv_data = output.getvalue()
    output.close()
    headers = {
        'Content-Type': 'text/csv; charset=utf-8',
        'Content-Disposition': 'attachment; filename=empleados.csv',
    }
    return Response(csv_data, headers=headers)


# Removed deprecated before_first_request hook; DB is created in __main__ and /init-db


if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(host='0.0.0.0', port=int(os.environ.get('PORT', 5000)), debug=True)
