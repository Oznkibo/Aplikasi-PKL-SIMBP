from flask import Flask, render_template, request, redirect, url_for, session, flash
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import func, case
from werkzeug.security import generate_password_hash, check_password_hash
import hashlib
from werkzeug.utils import secure_filename
from functools import wraps
from openpyxl import Workbook
from reportlab.pdfgen import canvas
from flask import send_file
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
import io
import os
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg'}

app = Flask(__name__)
app.secret_key = 'rahasia_super_aman'

# ==========================
# KONFIGURASI DATABASE
# ==========================
app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql+pymysql://root:180498@localhost/brigade_pangan'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
db = SQLAlchemy(app)

def decimal_to_dms(coord, is_lat=True):
    if coord is None:
        return "-"

    direction = ""
    if is_lat:
        direction = "N" if coord >= 0 else "S"
    else:
        direction = "E" if coord >= 0 else "W"

    coord = abs(coord)
    degrees = int(coord)
    minutes_float = (coord - degrees) * 60
    minutes = int(minutes_float)
    seconds = round((minutes_float - minutes) * 60)

    return f"{degrees}°{minutes}′{seconds}″ {direction}"


# ==========================
# DECORATOR LOGIN DAN ADMIN
# ==========================
def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session:
            flash('Silakan login terlebih dahulu.', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)
    return decorated_function

def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user_id' not in session or session.get('role') != 'admin':
            flash('Akses ditolak. Hanya admin yang dapat mengakses halaman ini.', 'danger')
            return redirect(url_for('beranda'))
        return f(*args, **kwargs)
    return decorated_function

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.',1)[1].lower() in ALLOWED_EXTENSIONS


# ==========================
# MODEL DATABASE
# ==========================
class User(db.Model):
    __tablename__ = 'user'
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(50), default='tamu')


class Brigade(db.Model):
    __tablename__ = 'brigade'
    id = db.Column(db.Integer, primary_key=True)
    nama_brigade = db.Column(db.String(100))
    desa = db.Column(db.String(100))
    kecamatan = db.Column(db.String(100))
    lahan_konsolidasi = db.Column(db.Float)
    nama_manager = db.Column(db.String(100))
    foto = db.Column(db.String(200))
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)

   
    alsintan_list = db.relationship(
        'Alsintan',
        backref='brigade',
        cascade='all, delete-orphan',
        lazy=True

    

    )



class Alsintan(db.Model):
    __tablename__ = 'alsintan'
    id = db.Column(db.Integer, primary_key=True)
    brigade_id = db.Column(db.Integer, db.ForeignKey('brigade.id'), nullable=False)
    nama_alsintan = db.Column(db.String(100))
    jumlah = db.Column(db.Integer)
    kondisi = db.Column(db.String(50))
    tahun_perolehan = db.Column(db.String(10))
    
# ==========================
# ROUTE LOGIN DAN LOGOUT
# ==========================
@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username'].strip()
        password = request.form['password'].strip()

        # Ambil user berdasarkan username
        user = db.session.execute(db.select(User).filter_by(username=username)).scalar()

        if user:
            # Cek password hash baru
            if check_password_hash(user.password_hash, password):
                pass_valid = True
            else:
                # Jika hash lama (SHA256)
                old_hash = hashlib.sha256(password.encode()).hexdigest()
                pass_valid = (user.password_hash == old_hash)

                # Jika cocok dengan hash lama, update ke metode baru
                if pass_valid:
                    user.password_hash = generate_password_hash(password)
                    db.session.commit()
                    print(f"✅ Password user '{username}' berhasil di-upgrade ke hash baru")

            if pass_valid:
                # Simpan session
                session['user_id'] = user.id
                session['username'] = user.username
                session['role'] = user.role

                # Redirect berdasarkan role
                if user.role == 'admin':
                    return redirect(url_for('beranda'))
                else:  # tamu
                    return redirect(url_for('beranda'))  # bisa diarahkan ke beranda juga
            else:
                return render_template('login.html', error='Username atau password salah')
        else:
            return render_template('login.html', error='User tidak ditemukan')

    return render_template('login.html')


@app.route('/logout')
def logout():
    session.clear()
    flash('Anda telah logout.', 'info')
    return redirect(url_for('login'))


# ==========================
# ROUTE HALAMAN
# ==========================
@app.route('/')
def home():
    return redirect(url_for('login'))


@app.route('/beranda')
@login_required
def beranda():
    brigades = Brigade.query.all()
    
    # -------------------
    # Statistik Kondisi
    # -------------------
    total_baik = db.session.query(func.sum(Alsintan.jumlah)).filter_by(kondisi="Baik").scalar() or 0
    total_ringan = db.session.query(func.sum(Alsintan.jumlah)).filter_by(kondisi="Rusak Ringan").scalar() or 0
    total_berat = db.session.query(func.sum(Alsintan.jumlah)).filter_by(kondisi="Rusak Berat").scalar() or 0

    # -------------------
    # Chart per Kecamatan
    # -------------------
    result = (
        db.session.query(Brigade.kecamatan, func.sum(Alsintan.jumlah))
        .join(Alsintan, Brigade.id == Alsintan.brigade_id)
        .group_by(Brigade.kecamatan)
        .all()
    )

    kecamatan_labels = [row[0] for row in result]
    kecamatan_totals = [row[1] for row in result]

    return render_template(
        "beranda.html",
        total_baik=total_baik,
        total_ringan=total_ringan,
        total_berat=total_berat,
        kecamatan_labels=kecamatan_labels,
        kecamatan_totals=kecamatan_totals
    )





@app.route('/profil_brigade')
@login_required
def profil_brigade():
    brigades = Brigade.query.all()
    return render_template('profil_brigade.html', brigades=brigades)


@app.route('/profil_brigade/<int:id>')
@login_required
def detail_brigade(id):
    brigade = Brigade.query.get_or_404(id)
    alsintans = Alsintan.query.filter_by(brigade_id=id).all()
    return render_template('detail_brigade.html', brigade=brigade, alsintans=alsintans)


# ==========================
# CRUD BRIGADE
# ==========================
# ===== TAMBAH BRIGADE =====
# ===== TAMBAH BRIGADE =====
@app.route('/brigade/tambah', methods=['GET', 'POST'])
@admin_required
def tambah_brigade():
    if request.method == 'POST':
        nama = request.form['nama_brigade']
        desa = request.form.get('desa')
        kecamatan = request.form.get('kecamatan')
        lahan = request.form.get('lahan_konsolidasi')
        manager = request.form.get('nama_manager')

        new_brigade = Brigade(
            nama_brigade=nama,
            desa=desa,
            kecamatan=kecamatan,
            lahan_konsolidasi=float(lahan) if lahan else 0,
            nama_manager=manager,
            latitude=float(lat) if lat else None,
            longitude=float(lng) if lng else None
        )

        # Upload foto
        foto_file = request.files.get('foto')
        if foto_file and foto_file.filename != "":
            if allowed_file(foto_file.filename):
                filename = secure_filename(f"{nama}_{foto_file.filename}")
                foto_file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                new_brigade.foto = filename
            else:
                flash("Format foto tidak valid. Hanya JPG/PNG yang diperbolehkan.", "danger")
                return redirect(request.url)

        db.session.add(new_brigade)
        db.session.commit()

        # Simpan Alsintan
        alsintan_list = request.form.getlist('alsintan_nama')
        jumlah_list = request.form.getlist('alsintan_jumlah')
        kondisi_list = request.form.getlist('alsintan_kondisi')
        tahun_list = request.form.getlist('alsintan_tahun')

        for i in range(len(alsintan_list)):
            if alsintan_list[i].strip() != "":
                als = Alsintan(
                    nama_alsintan=alsintan_list[i],
                    jumlah=int(jumlah_list[i]),
                    kondisi=kondisi_list[i],
                    tahun_perolehan=tahun_list[i],
                    brigade_id=new_brigade.id
                )
                db.session.add(als)
        db.session.commit()

        flash("Brigade beserta Alsintan berhasil ditambahkan!", "success")
        return redirect(url_for('profil_brigade'))

    return render_template('form_brigade.html', brigade=None)


# ===== EDIT BRIGADE =====
@app.route('/brigade/edit/<int:id>', methods=['GET', 'POST'])
@admin_required
def edit_brigade(id):
    brigade = Brigade.query.get_or_404(id)

    if request.method == 'POST':
        # =====================
        # UPDATE DATA BRIGADE
        # =====================
        brigade.nama_brigade = request.form['nama_brigade']
        brigade.desa = request.form.get('desa')
        brigade.kecamatan = request.form.get('kecamatan')

        lahan = request.form.get('lahan_konsolidasi')
        brigade.lahan_konsolidasi = float(lahan) if lahan else 0

        brigade.nama_manager = request.form.get('nama_manager')

        lat = request.form.get('latitude')
        lng = request.form.get('longitude')

        brigade.latitude = float(lat) if lat else None
        brigade.longitude = float(lng) if lng else None

        # =====================
        # UPDATE ALSINTAN
        # =====================
        brigade.alsintan_list.clear()

        nama_list = request.form.getlist('alsintan_nama')
        jumlah_list = request.form.getlist('alsintan_jumlah')
        kondisi_list = request.form.getlist('alsintan_kondisi')
        tahun_list = request.form.getlist('alsintan_tahun')

        for i in range(len(nama_list)):
            if nama_list[i].strip() != "":
                jumlah = int(jumlah_list[i]) if jumlah_list[i] else 0
                tahun = int(tahun_list[i]) if tahun_list[i] else None

                brigade.alsintan_list.append(
                    Alsintan(
                        nama_alsintan=nama_list[i],
                        jumlah=jumlah,
                        kondisi=kondisi_list[i],
                        tahun_perolehan=tahun,
                    )
                )

        db.session.commit()

        flash("Brigade dan Alsintan berhasil diupdate!", "success")
        return redirect(url_for('profil_brigade'))

    return render_template('form_brigade.html', brigade=brigade)






# ===== HAPUS BRIGADE =====
@app.route('/brigade/<int:id>/hapus', methods=['POST'])
def hapus_brigade(id):
    if 'user_id' not in session or session.get('role') != 'admin':
        flash('Anda tidak memiliki akses untuk menghapus data.', 'danger')
        return redirect(url_for('profil_brigade'))

    brigade = Brigade.query.get_or_404(id)
    db.session.delete(brigade)
    db.session.commit()
    flash('Data brigade berhasil dihapus.', 'success')
    return redirect(url_for('profil_brigade'))


# ==========================
# ROUTE ALSINTAN (tampil saja)
# ==========================
@app.route('/alsintan')
@login_required
def alsintan():
    jenis_selected = request.args.get('jenis')
    kondisi_selected = request.args.get('kondisi')
    tahun = request.args.get('tahun')

    brigades = Brigade.query.all()

    query = Alsintan.query.join(Brigade)

    if jenis_selected:
        query = query.filter(Alsintan.nama_alsintan == jenis_selected)

    if kondisi_selected:
        query = query.filter(Alsintan.kondisi == kondisi_selected)

    if tahun and tahun != "all":
        query = query.filter(Alsintan.tahun_perolehan == tahun)

    alsintans = query.all()

    # Hitung total sesuai filter
    total_semua = sum([a.jumlah for a in alsintans])
    total_baik = sum([a.jumlah for a in alsintans if a.kondisi == "Baik"])
    total_ringan = sum([a.jumlah for a in alsintans if a.kondisi == "Rusak Ringan"])
    total_berat = sum([a.jumlah for a in alsintans if a.kondisi == "Rusak Berat"])

    # Daftar jenis alsintan unik
    jenis_alsintan_list = (db.session.query(Alsintan.nama_alsintan)
    .distinct()
    .order_by(Alsintan.nama_alsintan)   
    .all()
    )

    jenis_alsintan_list = [j[0] for j in jenis_alsintan_list]

    return render_template(
    'alsintan.html',
    alsintans=alsintans,
    jenis_alsintan_list=jenis_alsintan_list,
    jenis_selected=jenis_selected,
    kondisi_selected=kondisi_selected,
    total_semua=total_semua,
    total_baik=total_baik,
    total_ringan=total_ringan,
    total_berat=total_berat
)



def decimal_to_dms(coord):
    if coord is None:
        return "-"
    deg = int(coord)
    min_float = abs(coord - deg) * 60
    minute = int(min_float)
    second = round((min_float - minute) * 60, 2)
    return f"{deg}°{minute}'{second}\""


@app.route('/export/alsintan/excel')
def export_alsintan_excel():
    brigades = Brigade.query.all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Rekap Alsintan Brigade"

    # ===== HEADER =====
    headers = [
        "Nama Brigade",
        "Manager",
        "Desa",
        "Kecamatan",
        "CH",
        "HT",
        "RTC",
        "TP",
        "TR4",
        "PA",
        "Koordinat (DMS)"
    ]
    ws.append(headers)

    # ===== ISI DATA =====
    for b in brigades:
        ch = ht = rtc = tp = tr4 = pa = 0

        for a in b.alsintan_list:
            nama = a.nama_alsintan.lower()
            jumlah = a.jumlah or 0

            if "combine" in nama:
                ch += jumlah
            elif "hand" in nama:
                ht += jumlah
            elif "rotavator" in nama:
                rtc += jumlah
            elif "transplanter" in nama:
                tp += jumlah
            elif "roda 4" in nama or "r4" in nama:
                tr4 += jumlah
            elif "pompa" in nama:
                pa += jumlah

        if b.latitude and b.longitude:
            koordinat = f"{decimal_to_dms(b.latitude)}, {decimal_to_dms(b.longitude)}"
        else:
            koordinat = "-"

        ws.append([
            b.nama_brigade,
            b.nama_manager or "-",
            b.desa or "-",
            b.kecamatan or "-",
            ch, ht, rtc, tp, tr4, pa,
            koordinat
        ])

    # ===== AUTO WIDTH (BIAR RAPI) =====
    for col in ws.columns:
        max_length = 0
        col_letter = col[0].column_letter
        for cell in col:
            if cell.value:
                max_length = max(max_length, len(str(cell.value)))
        ws.column_dimensions[col_letter].width = max_length + 2

    stream = io.BytesIO()
    wb.save(stream)
    stream.seek(0)

    return send_file(
        stream,
        as_attachment=True,
        download_name="rekap_alsintan_brigade_pangan.xlsx"
    )


@app.route('/export/alsintan/pdf')
def export_alsintan_pdf():
    brigades = Brigade.query.all()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=25,
        leftMargin=25,
        topMargin=25,
        bottomMargin=25
    )

    styles = getSampleStyleSheet()
    elements = []

    # ===== JUDUL =====
    elements.append(Paragraph(
        "<b>REKAPITULASI ALSINTAN BRIGADE PANGAN</b>",
        styles['Title']
    ))
    elements.append(Spacer(1, 12))

    # ===== HEADER TABEL =====
    table_data = [[
        "Nama Brigade",
        "Manager",
        "Desa",
        "Kecamatan",
        "CH",
        "HT",
        "RTC",
        "TP",
        "TR4",
        "PA",
        "Koordinat (DMS)"
    ]]

    # ===== ISI DATA =====
    for b in brigades:
        # default jumlah
        ch = ht = rtc = tp = tr4 = pa = 0

        for a in b.alsintan_list:
            nama = a.nama_alsintan.lower()
            jumlah = a.jumlah or 0

            if "combine" in nama:
                ch += jumlah
            elif "hand" in nama:
                ht += jumlah
            elif "rotavator" in nama:
                rtc += jumlah
            elif "transplanter" in nama:
                tp += jumlah
            elif "roda 4" in nama or "r4" in nama:
                tr4 += jumlah
            elif "pompa" in nama:
                pa += jumlah

        # koordinat
        if b.latitude and b.longitude:
            koordinat = f"{decimal_to_dms(b.latitude)}, {decimal_to_dms(b.longitude)}"
        else:
            koordinat = "-"

        table_data.append([
            b.nama_brigade,
            b.nama_manager or "-",
            b.desa or "-",
            b.kecamatan or "-",
            ch, ht, rtc, tp, tr4, pa,
            koordinat
        ])

    table = Table(table_data, repeatRows=1)

    table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#198754")),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('FONTNAME', (0,0), (-1,0), 'Helvetica-Bold'),
        ('ALIGN', (4,1), (-2,-1), 'CENTER'),
        ('ALIGN', (0,0), (-1,-1), 'CENTER'),
        ('FONTSIZE', (0,0), (-1,-1), 8),
        ('GRID', (0,0), (-1,-1), 0.5, colors.black),
        ('BACKGROUND', (0,1), (-1,-1), colors.whitesmoke),
    ]))

    elements.append(table)
    doc.build(elements)

    buffer.seek(0)
    return send_file(
        buffer,
        as_attachment=True,
        download_name="rekap_alsintan_brigade_pangan.pdf"
    )



@app.route('/lokasi_brigade')
@login_required
def lokasi_brigade():
    brigades = Brigade.query.filter(
        Brigade.latitude.isnot(None),
        Brigade.longitude.isnot(None)
    ).all()

    return render_template(
        'lokasi_brigade.html',
        brigades=brigades,
        decimal_to_dms=decimal_to_dms
    )

# ==========================
# INISIALISASI DATABASE
# ==========================
with app.app_context():
    db.create_all()


# ==========================
# MENJALANKAN SERVER
# ==========================
if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)
