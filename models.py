from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

class User(db.Model):
    __tablename__ = "user"
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(100))
    password_hash = db.Column(db.String(255))
    role = db.Column(db.String(50), default="tamu")

class Brigade(db.Model):
    __tablename__ = "brigade"
    id = db.Column(db.Integer, primary_key=True)
    nama_brigade = db.Column(db.String(100))
    nama_manager = db.Column(db.String(100))
    desa = db.Column(db.String(100))
    kecamatan = db.Column(db.String(100))
    lahan_konsolidasi = db.Column(db.Float)
    foto = db.Column(db.String(200))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)

class Alsintan(db.Model):
    __tablename__ = "alsintan"
    id = db.Column(db.Integer, primary_key=True)
    brigade_id = db.Column(db.Integer, db.ForeignKey("brigade.id"))
    nama_alsintan = db.Column(db.String(100))
    jumlah = db.Column(db.Integer)
    kondisi = db.Column(db.String(100))
    tahun_perolehan = db.Column(db.String(20))
