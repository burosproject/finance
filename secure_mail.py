from better_profanity import profanity
import re
import hashlib
import secrets
from flask import Flask, render_template, redirect, request, current_app, session, flash
import os
import json
from datetime import datetime, timedelta

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)

# Güvenli dosya depolama
USERS_FILE = 'secure_users.json'
MAIL_FILE = 'secure_mail.json'

def encrypt_message(message, key):
    """Basit şifreleme - gerçek uygulamada daha güçlü şifreleme kullanın"""
    encoded = message.encode()
    key_bytes = hashlib.sha256(key.encode()).digest()
    encrypted = bytearray()
    for i, byte in enumerate(encoded):
        encrypted.append(byte ^ key_bytes[i % len(key_bytes)])
    return encrypted.hex()

def decrypt_message(encrypted_hex, key):
    """Basit şifre çözme"""
    encrypted = bytes.fromhex(encrypted_hex)
    key_bytes = hashlib.sha256(key.encode()).digest()
    decrypted = bytearray()
    for i, byte in enumerate(encrypted):
        decrypted.append(byte ^ key_bytes[i % len(key_bytes)])
    return decrypted.decode()

def generate_nickname():
    """Rastgele anonim takma ad oluştur"""
    adjectives = ["Gizli", "Anonim", "Gizemli", "Sessiz", "Gölge", "Rüya", "Yıldız", "Bulut"]
    nouns = ["Kartal", "Kedi", "Kurt", "Kuş", "Balık", "Ağaç", "Çiçek", "Kelebek"]
    number = secrets.randbelow(9999)
    return f"{secrets.choice(adjectives)}{secrets.choice(nouns)}{number}"

def load_secure_users():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, 'r') as f:
            return json.load(f)
    return {"users": {}, "nicknames": {}}

def save_secure_users(data):
    with open(USERS_FILE, 'w') as f:
        json.dump(data, f)

def load_secure_mail():
    if os.path.exists(MAIL_FILE):
        with open(MAIL_FILE, 'r') as f:
            return json.load(f)
    return {"messages": [], "next_id": 1}

def save_secure_mail(data):
    with open(MAIL_FILE, 'w') as f:
        json.dump(data, f)

def get_current_user():
    if 'user_id' in session:
        return session['user_id']
    return None

def get_user_data(user_id):
    users_data = load_secure_users()
    return users_data["users"].get(user_id, {"nickname": "", "inbox": [], "sent": [], "blocked": [], "created": ""})

def save_user_data(user_id, data):
    users_data = load_secure_users()
    users_data["users"][user_id] = data
    save_secure_users(users_data)

@app.route('/')
def index():
    user_id = get_current_user()
    if user_id:
        return redirect('/inbox')
    return render_template('secure_index.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        nickname = request.form.get('nickname', '').strip()
        if not nickname or len(nickname) < 3:
            flash('Takma ad en az 3 karakter olmalıdır', 'error')
            return render_template('register.html')
        
        users_data = load_secure_users()
        
        # Takma adın kullanılıp kullanılmadığını kontrol et
        for user_data in users_data["users"].values():
            if user_data.get("nickname") == nickname:
                flash('Bu takma ad zaten kullanılıyor', 'error')
                return render_template('register.html')
        
        # Yeni kullanıcı oluştur
        user_id = secrets.token_hex(16)
        users_data["users"][user_id] = {
            "nickname": nickname,
            "inbox": [],
            "sent": [],
            "blocked": [],
            "created": datetime.now().isoformat(),
            "last_active": datetime.now().isoformat()
        }
        save_secure_users(users_data)
        
        session['user_id'] = user_id
        flash('Başarıyla kayıt oldunuz!', 'success')
        return redirect('/inbox')
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        nickname = request.form.get('nickname', '').strip()
        if not nickname:
            flash('Takma ad giriniz', 'error')
            return render_template('login.html')
        
        users_data = load_secure_users()
        
        # Kullanıcıyı bul
        for user_id, user_data in users_data["users"].items():
            if user_data.get("nickname") == nickname:
                session['user_id'] = user_id
                user_data["last_active"] = datetime.now().isoformat()
                save_secure_users(users_data)
                flash('Hoş geldiniz!', 'success')
                return redirect('/inbox')
        
        flash('Bu takma ad bulunamadı', 'error')
        return render_template('login.html')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    flash('Güvenli şekilde çıkış yaptınız', 'info')
    return redirect('/')

@app.route('/inbox')
def inbox():
    user_id = get_current_user()
    if not user_id:
        return redirect('/')
    
    user_data = get_user_data(user_id)
    mail_data = load_secure_mail()
    
    # Gelen mesajları işle
    messages = []
    for msg in mail_data["messages"]:
        if msg["to_nickname"] == user_data["nickname"] and msg["id"] not in user_data["inbox"]:
            user_data["inbox"].append(msg["id"])
    
    save_user_data(user_id, user_data)
    
    # Gelen mesajları getir
    for msg_id in user_data["inbox"]:
        for msg in mail_data["messages"]:
            if msg["id"] == msg_id:
                messages.append(msg)
    
    return render_template('inbox.html', 
                         nickname=user_data["nickname"], 
                         messages=messages,
                         user_id=user_id)

@app.route('/compose', methods=['GET', 'POST'])
def compose():
    user_id = get_current_user()
    if not user_id:
        return redirect('/')
    
    user_data = get_user_data(user_id)
    
    if request.method == 'POST':
        to_nickname = request.form.get('to', '').strip()
        subject = request.form.get('subject', '').strip()
        message = request.form.get('message', '').strip()
        
        if not to_nickname or not subject or not message:
            flash('Tüm alanları doldurun', 'error')
            return render_template('compose.html', nickname=user_data["nickname"])
        
        if len(message) > 2000:
            flash('Mesaj çok uzun (max 2000 karakter)', 'error')
            return render_template('compose.html', nickname=user_data["nickname"])
        
        # Alıcıyı kontrol et
        users_data = load_secure_users()
        recipient_exists = False
        for user_data_check in users_data["users"].values():
            if user_data_check.get("nickname") == to_nickname:
                recipient_exists = True
                break
        
        if not recipient_exists:
            flash('Bu takma ad bulunamadı', 'error')
            return render_template('compose.html', nickname=user_data["nickname"])
        
        # Mesajı şifrele ve kaydet
        mail_data = load_secure_mail()
        encryption_key = secrets.token_hex(16)
        
        encrypted_message = encrypt_message(message, encryption_key)
        
        new_message = {
            "id": mail_data["next_id"],
            "from_nickname": user_data["nickname"],
            "to_nickname": to_nickname,
            "subject": profanity.censor(subject),
            "encrypted_message": encrypted_message,
            "encryption_key": encryption_key,
            "timestamp": datetime.now().isoformat(),
            "read": False
        }
        
        mail_data["messages"].append(new_message)
        mail_data["next_id"] += 1
        save_secure_mail(mail_data)
        
        # Gönderilen mesajlara ekle
        user_data["sent"].append(new_message["id"])
        save_user_data(user_id, user_data)
        
        flash('Mesaj başarıyla gönderildi!', 'success')
        return redirect('/inbox')
    
    return render_template('compose.html', nickname=user_data["nickname"])

@app.route('/read/<int:message_id>')
def read_message(message_id):
    user_id = get_current_user()
    if not user_id:
        return redirect('/')
    
    user_data = get_user_data(user_id)
    mail_data = load_secure_mail()
    
    # Mesajı bul
    message = None
    for msg in mail_data["messages"]:
        if msg["id"] == message_id and msg["to_nickname"] == user_data["nickname"]:
            message = msg
            break
    
    if not message:
        flash('Mesaj bulunamadı', 'error')
        return redirect('/inbox')
    
    # Mesajı çöz
    try:
        decrypted_message = decrypt_message(message["encrypted_message"], message["encryption_key"])
        message["decrypted_message"] = profanity.censor(decrypted_message)
    except:
        message["decrypted_message"] = "[Mesaj çözülemedi]"
    
    # Okundu olarak işaretle
    message["read"] = True
    save_secure_mail(mail_data)
    
    return render_template('read_message.html', 
                         nickname=user_data["nickname"], 
                         message=message)

@app.route('/sent')
def sent_messages():
    user_id = get_current_user()
    if not user_id:
        return redirect('/')
    
    user_data = get_user_data(user_id)
    mail_data = load_secure_mail()
    
    sent_messages = []
    for msg_id in user_data["sent"]:
        for msg in mail_data["messages"]:
            if msg["id"] == msg_id:
                sent_messages.append(msg)
    
    return render_template('sent.html', 
                         nickname=user_data["nickname"], 
                         messages=sent_messages)

@app.route('/delete/<int:message_id>')
def delete_message(message_id):
    user_id = get_current_user()
    if not user_id:
        return redirect('/')
    
    user_data = get_user_data(user_id)
    mail_data = load_secure_mail()
    
    # Mesajı sil
    if message_id in user_data["inbox"]:
        user_data["inbox"].remove(message_id)
        save_user_data(user_id, user_data)
    
    # Mail veritabanından da sil (isteğe bağlı)
    mail_data["messages"] = [msg for msg in mail_data["messages"] if msg["id"] != message_id]
    save_secure_mail(mail_data)
    
    flash('Mesaj silindi', 'info')
    return redirect('/inbox')

if __name__ == '__main__':
    app.run(port=8080, debug=True)
