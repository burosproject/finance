from flask import Flask, render_template, request, redirect, session, flash
import secrets
import json
import os
import hashlib
from datetime import datetime
import base64

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

# Dosyalar
USERS_FILE = 'users_secure.json'
MAIL_FILE = 'mail_secure.json'

def hash_password(password, salt=None):
    """Şifreyi güvenli şekilde hash'le"""
    if salt is None:
        salt = secrets.token_hex(16)
    
    password_hash = hashlib.pbkdf2_hmac('sha256', 
                                      password.encode('utf-8'), 
                                      salt.encode('utf-8'), 
                                      100000)
    return {
        'hash': base64.b64encode(password_hash).decode('utf-8'),
        'salt': salt
    }

def verify_password(password, stored_hash_data):
    """Şifreyi doğrula"""
    password_hash = hashlib.pbkdf2_hmac('sha256', 
                                      password.encode('utf-8'), 
                                      stored_hash_data['salt'].encode('utf-8'), 
                                      100000)
    computed_hash = base64.b64encode(password_hash).decode('utf-8')
    return computed_hash == stored_hash_data['hash']

def load_data(filename, default_data):
    if os.path.exists(filename):
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                return json.load(f)
        except:
            return default_data
    return default_data

def save_data(filename, data):
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        return True
    except:
        return False

def encrypt_message(text, key):
    """Basit şifreleme"""
    encrypted = []
    for i, char in enumerate(text):
        key_char = key[i % len(key)]
        encrypted.append(chr(ord(char) ^ ord(key_char)))
    return ''.join(encrypted)

def decrypt_message(encrypted_text, key):
    """Basit şifre çözme"""
    return encrypt_message(encrypted_text, key)  # XOR simetriktir

@app.route('/')
def index():
    if 'user_id' in session:
        return redirect('/inbox')
    return render_template('gmail_index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        email = request.form.get('email', '').strip()
        password = request.form.get('password', '')
        confirm_password = request.form.get('confirm_password', '')
        
        # Validasyon
        if not username or len(username) < 3:
            flash('Kullanıcı adı en az 3 karakter olmalı', 'error')
            return render_template('gmail_register.html')
        
        if not email or '@' not in email:
            flash('Geçerli bir e-posta adresi girin', 'error')
            return render_template('gmail_register.html')
        
        if not password or len(password) < 6:
            flash('Şifre en az 6 karakter olmalı', 'error')
            return render_template('gmail_register.html')
        
        if password != confirm_password:
            flash('Şifreler eşleşmiyor', 'error')
            return render_template('gmail_register.html')
        
        users = load_data(USERS_FILE, {})
        
        if username in users:
            flash('Bu kullanıcı adı zaten kullanılıyor', 'error')
            return render_template('gmail_register.html')
        
        # Yeni kullanıcı - şifreyi hash'le
        password_data = hash_password(password)
        
        users[username] = {
            'email': email,
            'password': password_data,  # Hash'lenmiş şifre
            'created': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'inbox': [],
            'sent': [],
            'drafts': [],
            'starred': [],
            'trash': []
        }
        
        if save_data(USERS_FILE, users):
            session['user_id'] = username
            flash('Başarıyla kayıt oldunuz!', 'success')
            return redirect('/inbox')
        else:
            flash('Kayıt hatası', 'error')
    
    return render_template('gmail_register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        if not username or not password:
            flash('Kullanıcı adı ve şifre girin', 'error')
            return render_template('gmail_login.html')
        
        users = load_data(USERS_FILE, {})
        
        if username in users:
            # Şifreyi doğrula
            if verify_password(password, users[username]['password']):
                session['user_id'] = username
                flash('Hoş geldiniz!', 'success')
                return redirect('/inbox')
            else:
                flash('Hatalı şifre', 'error')
        else:
            flash('Kullanıcı bulunamadı', 'error')
    
    return render_template('gmail_login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Güvenli şekilde çıkış yapıldı', 'info')
    return redirect('/')

@app.route('/inbox')
def inbox():
    if 'user_id' not in session:
        return redirect('/')
    
    username = session['user_id']
    users = load_data(USERS_FILE, {})
    mails = load_data(MAIL_FILE, [])
    
    # Kullanıcının gelen mesajlarını filtrele
    user_mails = []
    for mail in mails:
        if mail['to'] == username:
            user_mails.append(mail)
            # Okunmamış mesajları inbox listesine ekle
            if mail['id'] not in users[username]['inbox']:
                users[username]['inbox'].append(mail['id'])
    
    save_data(USERS_FILE, users)
    
    # Mesajları tarihe göre sırala
    user_mails.sort(key=lambda x: x['time'], reverse=True)
    
    return render_template('gmail_inbox.html', 
                         username=username, 
                         user_info=users[username],
                         mails=user_mails)

@app.route('/compose', methods=['GET', 'POST'])
def compose():
    if 'user_id' not in session:
        return redirect('/')
    
    username = session['user_id']
    users = load_data(USERS_FILE, {})
    
    if request.method == 'POST':
        to_email = request.form.get('to', '').strip()
        subject = request.form.get('subject', '').strip()
        message = request.form.get('message', '').strip()
        
        if not to_email or not subject or not message:
            flash('Tüm alanları doldurun', 'error')
            return render_template('gmail_compose.html', username=username)
        
        # E-posta adresine göre kullanıcı bul
        to_username = None
        for user, user_data in users.items():
            if user_data['email'] == to_email:
                to_username = user
                break
        
        if not to_username:
            flash('Bu e-posta adresi bulunamadı', 'error')
            return render_template('gmail_compose.html', username=username)
        
        # Mesajı şifrele
        encryption_key = secrets.token_hex(16)
        encrypted_message = encrypt_message(message, encryption_key)
        
        # Yeni mesaj
        mails = load_data(MAIL_FILE, [])
        new_mail = {
            'id': len(mails) + 1,
            'from': username,
            'from_email': users[username]['email'],
            'to': to_username,
            'to_email': to_email,
            'subject': subject,
            'message': encrypted_message,
            'key': encryption_key,
            'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'read': False,
            'starred': False,
            'trash': False
        }
        
        mails.append(new_mail)
        
        # Göndericiye ekle
        users[username]['sent'].append(new_mail['id'])
        
        if save_data(MAIL_FILE, mails) and save_data(USERS_FILE, users):
            flash('Mesaj başarıyla gönderildi!', 'success')
            return redirect('/inbox')
        else:
            flash('Gönderim hatası', 'error')
    
    return render_template('gmail_compose.html', username=username)

@app.route('/read/<int:mail_id>')
def read_mail(mail_id):
    if 'user_id' not in session:
        return redirect('/')
    
    username = session['user_id']
    users = load_data(USERS_FILE, {})
    mails = load_data(MAIL_FILE, [])
    
    # Mesajı bul
    mail = None
    for m in mails:
        if m['id'] == mail_id and m['to'] == username:
            mail = m
            break
    
    if not mail:
        flash('Mesaj bulunamadı', 'error')
        return redirect('/inbox')
    
    # Mesajı çöz
    try:
        decrypted_message = decrypt_message(mail['message'], mail['key'])
        mail['decrypted'] = decrypted_message
    except:
        mail['decrypted'] = '[Mesaj okunamıyor]'
    
    # Okundu olarak işaretle
    mail['read'] = True
    save_data(MAIL_FILE, mails)
    
    return render_template('gmail_read.html', 
                         username=username, 
                         user_info=users[username],
                         mail=mail)

@app.route('/sent')
def sent():
    if 'user_id' not in session:
        return redirect('/')
    
    username = session['user_id']
    users = load_data(USERS_FILE, {})
    mails = load_data(MAIL_FILE, [])
    
    # Gönderilen mesajları bul
    sent_mails = []
    for mail_id in users[username]['sent']:
        for mail in mails:
            if mail['id'] == mail_id:
                sent_mails.append(mail)
                break
    
    # Tarihe göre sırala
    sent_mails.sort(key=lambda x: x['time'], reverse=True)
    
    return render_template('gmail_sent.html', 
                         username=username,
                         user_info=users[username], 
                         mails=sent_mails)

@app.route('/star/<int:mail_id>')
def star_mail(mail_id):
    if 'user_id' not in session:
        return redirect('/')
    
    username = session['user_id']
    users = load_data(USERS_FILE, {})
    mails = load_data(MAIL_FILE, [])
    
    # Mesajı bul ve yıldızla
    for mail in mails:
        if mail['id'] == mail_id and mail['to'] == username:
            mail['starred'] = not mail['starred']
            if mail['starred'] and mail_id not in users[username]['starred']:
                users[username]['starred'].append(mail_id)
            elif not mail['starred'] and mail_id in users[username]['starred']:
                users[username]['starred'].remove(mail_id)
            break
    
    save_data(MAIL_FILE, mails)
    save_data(USERS_FILE, users)
    
    return redirect(request.referrer or '/inbox')

@app.route('/delete/<int:mail_id>')
def delete_mail(mail_id):
    if 'user_id' not in session:
        return redirect('/')
    
    username = session['user_id']
    users = load_data(USERS_FILE, {})
    mails = load_data(MAIL_FILE, [])
    
    # Çöpe taşı
    for mail in mails:
        if mail['id'] == mail_id and mail['to'] == username:
            mail['trash'] = True
            if mail_id not in users[username]['trash']:
                users[username]['trash'].append(mail_id)
            break
    
    save_data(MAIL_FILE, mails)
    save_data(USERS_FILE, users)
    
    flash('Mesaj çöpe taşındı', 'info')
    return redirect('/inbox')

@app.route('/profile')
def profile():
    if 'user_id' not in session:
        return redirect('/')
    
    username = session['user_id']
    users = load_data(USERS_FILE, {})
    
    return render_template('gmail_profile.html', 
                         username=username,
                         user_info=users[username])

if __name__ == '__main__':
    print("Modern Gmail Stil E-posta Sistemi Baslatiliyor...")
    print("Tarayicidan http://localhost:5000 adresine gidin")
    app.run(host='0.0.0.0', port=5000, debug=True)
