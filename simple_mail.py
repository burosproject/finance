from flask import Flask, render_template, request, redirect, session, flash
import secrets
import json
import os
from datetime import datetime
import hashlib

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

# Basit dosya depolama
USERS_FILE = 'users.json'
MAIL_FILE = 'mail.json'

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

def simple_encrypt(text, key):
    """Basit şifreleme"""
    result = ""
    for i, char in enumerate(text):
        key_char = key[i % len(key)]
        result += chr(ord(char) ^ ord(key_char))
    return result

def simple_decrypt(encrypted_text, key):
    """Basit şifre çözme"""
    return simple_encrypt(encrypted_text, key)  # XOR simetriktir

@app.route('/')
def index():
    if 'username' in session:
        return redirect('/inbox')
    return render_template('simple_index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        if not username or len(username) < 3:
            flash('Kullanıcı adı en az 3 karakter olmalı', 'error')
            return render_template('simple_register.html')
        
        users = load_data(USERS_FILE, {})
        
        if username in users:
            flash('Bu kullanıcı adı zaten kullanılıyor', 'error')
            return render_template('simple_register.html')
        
        # Yeni kullanıcı
        users[username] = {
            'created': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'inbox': [],
            'sent': []
        }
        
        if save_data(USERS_FILE, users):
            session['username'] = username
            flash('Başarıyla kayıt oldunuz!', 'success')
            return redirect('/inbox')
        else:
            flash('Kayıt hatası', 'error')
    
    return render_template('simple_register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username', '').strip()
        if not username:
            flash('Kullanıcı adı girin', 'error')
            return render_template('simple_login.html')
        
        users = load_data(USERS_FILE, {})
        
        if username in users:
            session['username'] = username
            flash('Hoş geldiniz!', 'success')
            return redirect('/inbox')
        else:
            flash('Kullanıcı bulunamadı', 'error')
    
    return render_template('simple_login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('Çıkış yapıldı', 'info')
    return redirect('/')

@app.route('/inbox')
def inbox():
    if 'username' not in session:
        return redirect('/')
    
    username = session['username']
    users = load_data(USERS_FILE, {})
    mails = load_data(MAIL_FILE, [])
    
    # Kullanıcının gelen mesajlarını filtrele
    user_mails = []
    for mail in mails:
        if mail['to'] == username and mail['id'] not in users[username]['inbox']:
            users[username]['inbox'].append(mail['id'])
            user_mails.append(mail)
    
    save_data(USERS_FILE, users)
    
    return render_template('simple_inbox.html', 
                         username=username, 
                         mails=user_mails)

@app.route('/compose', methods=['GET', 'POST'])
def compose():
    if 'username' not in session:
        return redirect('/')
    
    if request.method == 'POST':
        to_user = request.form.get('to', '').strip()
        subject = request.form.get('subject', '').strip()
        message = request.form.get('message', '').strip()
        
        if not to_user or not subject or not message:
            flash('Tüm alanları doldurun', 'error')
            return render_template('simple_compose.html')
        
        users = load_data(USERS_FILE, {})
        
        if to_user not in users:
            flash('Kullanıcı bulunamadı', 'error')
            return render_template('simple_compose.html')
        
        # Mesajı şifrele
        encryption_key = secrets.token_hex(8)
        encrypted_message = simple_encrypt(message, encryption_key)
        
        # Yeni mesaj
        mails = load_data(MAIL_FILE, [])
        new_mail = {
            'id': len(mails) + 1,
            'from': session['username'],
            'to': to_user,
            'subject': subject,
            'message': encrypted_message,
            'key': encryption_key,
            'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'read': False
        }
        
        mails.append(new_mail)
        
        # Göndericiye ekle
        users[session['username']]['sent'].append(new_mail['id'])
        
        if save_data(MAIL_FILE, mails) and save_data(USERS_FILE, users):
            flash('Mesaj gönderildi!', 'success')
            return redirect('/inbox')
        else:
            flash('Gönderim hatası', 'error')
    
    return render_template('simple_compose.html')

@app.route('/read/<int:mail_id>')
def read_mail(mail_id):
    if 'username' not in session:
        return redirect('/')
    
    username = session['username']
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
        decrypted_message = simple_decrypt(mail['message'], mail['key'])
        mail['decrypted'] = decrypted_message
    except:
        mail['decrypted'] = '[Mesaj okunamıyor]'
    
    # Okundu olarak işaretle
    mail['read'] = True
    save_data(MAIL_FILE, mails)
    
    return render_template('simple_read.html', 
                         username=username, 
                         mail=mail)

@app.route('/sent')
def sent():
    if 'username' not in session:
        return redirect('/')
    
    username = session['username']
    users = load_data(USERS_FILE, {})
    mails = load_data(MAIL_FILE, [])
    
    # Gönderilen mesajları bul
    sent_mails = []
    for mail_id in users[username]['sent']:
        for mail in mails:
            if mail['id'] == mail_id:
                sent_mails.append(mail)
                break
    
    return render_template('simple_sent.html', 
                         username=username, 
                         mails=sent_mails)

@app.route('/delete/<int:mail_id>')
def delete_mail(mail_id):
    if 'username' not in session:
        return redirect('/')
    
    username = session['username']
    users = load_data(USERS_FILE, {})
    mails = load_data(MAIL_FILE, [])
    
    # Gelen kutusundan çıkar
    if mail_id in users[username]['inbox']:
        users[username]['inbox'].remove(mail_id)
        save_data(USERS_FILE, users)
    
    # Mesajı sil (isteğe bağlı)
    mails = [m for m in mails if m['id'] != mail_id]
    save_data(MAIL_FILE, mails)
    
    flash('Mesaj silindi', 'info')
    return redirect('/inbox')

if __name__ == '__main__':
    print("Gizli Posta Sistemi Baslatiliyor...")
    print("Tarayicidan http://localhost:5000 adresine gidin")
    print("Flask Development Server kullaniliyor")
    app.run(host='0.0.0.0', port=5000, debug=True)
