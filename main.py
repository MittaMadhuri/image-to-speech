from flask import Flask, render_template, request, redirect, url_for, session, flash, send_from_directory
from werkzeug.utils import secure_filename
import os
import cv2
import easyocr
import matplotlib.pyplot as plt
from datetime import datetime
from gtts import gTTS  # For text-to-speech
from googletrans import Translator  # For translation

# Initialize Flask app
app = Flask(__name__)
app.secret_key = "your_secret_key"  # Required for session management
app.config['UPLOAD_FOLDER'] = 'uploads/'  # Folder to store uploaded images
app.config['OUTPUT_FOLDER'] = 'output/'  # Folder to store processed images and audio files

# Ensure upload and output folders exist
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
os.makedirs(app.config['OUTPUT_FOLDER'], exist_ok=True)

# Dummy user database (replace with a proper database like SQLite for production)
users_db = {}

# Serve uploaded files (e.g., images)
@app.route('/uploads/<filename>')
def uploaded_file(filename):
    return send_from_directory(app.config['UPLOAD_FOLDER'], filename)

# Serve output files (e.g., processed images and audio files)
@app.route('/output/<filename>')
def output_file(filename):
    return send_from_directory(app.config['OUTPUT_FOLDER'], filename)

# Step 1: OCR - Extract text from the image using EasyOCR
def extract_text_from_image(image_path):
    reader = easyocr.Reader(['en'])  # For English text
    result = reader.readtext(image_path)
    extracted_text = "\n".join([text for _, text, _ in result])  # Concatenate all detected text
    return extracted_text, result

# Step 2: Overlay OCR text on the image
def overlay_ocr_text(img_path, save_name):
    img = cv2.imread(img_path)
    img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    
    # Recognize text
    result = easyocr.Reader(['en']).readtext(img_path)
    
    # Overlay bounding boxes and text
    for bbox, text, prob in result:
        if prob >= 0.2:  # Only include text with high confidence
            top_left = tuple(map(int, bbox[0]))
            bottom_right = tuple(map(int, bbox[2]))
            
            # Draw rectangle around text
            cv2.rectangle(img=img, pt1=top_left, pt2=bottom_right, color=(255, 0, 0), thickness=5)
            
            # Add recognized text above the rectangle
            cv2.putText(img=img, text=text, org=(top_left[0], top_left[1] - 10),
                        fontFace=cv2.FONT_HERSHEY_SIMPLEX, fontScale=1, color=(255, 0, 0), thickness=3)
    
    # Save the processed image
    output_path = os.path.join(app.config['OUTPUT_FOLDER'], f'{save_name}_overlay.jpg')
    plt.imsave(output_path, img)
    return output_path

# Step 3: Convert text to speech and save as MP3 for multiple languages
def text_to_speech_multilingual(text, translations, save_name):
    audio_files = {}
    languages = {
        'en': 'English',
        'ta': 'Tamil',
        'fr': 'French',
        'hi': 'Hindi',
        'te': 'Telugu',
        'ml': 'Malayalam'
    }
    
    for lang_code, lang_name in languages.items():
        tts_text = text if lang_code == 'en' else translations.get(lang_code, "Translation unavailable")
        tts = gTTS(text=tts_text, lang=lang_code)
        audio_path = os.path.join(app.config['OUTPUT_FOLDER'], f'{save_name}_{lang_code}.mp3')
        tts.save(audio_path)
        audio_files[lang_code] = audio_path
    
    return audio_files

# Step 4: Translate text to multiple languages
def translate_text(text, target_languages):
    translator = Translator()
    translations = {}
    for lang in target_languages:
        translated = translator.translate(text, dest=lang)
        translations[lang] = translated.text
    return translations

# Routes
@app.route('/')
def index():
    if 'username' in session:
        return redirect(url_for('home'))
    return redirect(url_for('login'))

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        if username in users_db:
            flash("Username already exists!")
            return redirect(url_for('signup'))
        users_db[username] = password
        flash("Signup successful! Please log in.")
        return redirect(url_for('login'))
    return render_template('signup.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        if username in users_db and users_db[username] == password:
            session['username'] = username
            return redirect(url_for('home'))
        flash("Invalid username or password!")
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.pop('username', None)
    return redirect(url_for('login'))

@app.route('/home', methods=['GET', 'POST'])
def home():
    if 'username' not in session:
        return redirect(url_for('login'))
    if request.method == 'POST':
        if 'file' not in request.files:
            flash("No file uploaded!")
            return redirect(url_for('home'))
        file = request.files['file']
        if file.filename == '':
            flash("No selected file!")
            return redirect(url_for('home'))
        if file:
            filename = secure_filename(file.filename)
            filepath = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            file.save(filepath)
            
            # Extract text and overlay OCR
            extracted_text, _ = extract_text_from_image(filepath)
            timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
            output_image_path = overlay_ocr_text(filepath, f'processed_{timestamp}')
            
            # Translate extracted text to Tamil, French, Hindi, Telugu, and Malayalam
            target_languages = ['ta', 'fr', 'hi', 'te', 'ml']  # Tamil, French, Hindi, Telugu, Malayalam
            translations = translate_text(extracted_text, target_languages)
            
            # Generate audio files for all languages
            audio_files = text_to_speech_multilingual(extracted_text, translations, f'audio_{timestamp}')
            
            # Prepare URLs for audio files
            audio_urls = {lang: url_for('output_file', filename=os.path.basename(path)) for lang, path in audio_files.items()}
            
            # Pass results to result page
            return render_template('result.html', 
                                   text=extracted_text, 
                                   original_image=url_for('uploaded_file', filename=filename),
                                   processed_image=url_for('output_file', filename=os.path.basename(output_image_path)),
                                   audio_urls=audio_urls,
                                   translations=translations)
    return render_template('home.html')

if __name__ == '__main__':
    app.run(debug=True)