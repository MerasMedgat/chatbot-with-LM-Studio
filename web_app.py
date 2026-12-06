from flask import Flask, render_template, request, jsonify, session, g
import json
import os
import secrets
from dotenv import load_dotenv
from chat import chat_with_lm_studio, load_context, SAFETY_RULES
from app.assistant import SupportAssistant
from app.audit_logger import AuditLogger
from app.human_review import ReviewQueue

# Load environment variables
load_dotenv()

app = Flask(__name__)
# no default key in code anymore: if SECRET_KEY is not set we generate a random one
app.secret_key = os.getenv('SECRET_KEY') or secrets.token_hex(32)

# LM Studio configuration
LM_STUDIO_BASE_URL = os.getenv("LM_STUDIO_BASE_URL", "http://localhost:1234")

# Flask session is a cookie on the client side. Before, the whole system prompt
# with context.txt was saved there (more than the 4 KB cookie limit). Now the
# system prompt is built on every request and only last masked messages are kept.
MAX_HISTORY = 6


def ask_lm_studio(prompt):
    # prompt here is already masked by SupportAssistant
    history = session.get('history', [])
    history.append({"role": "user", "content": prompt})
    answer = chat_with_lm_studio([g.system_message] + history)
    history.append({"role": "assistant", "content": answer})
    session['history'] = history[-MAX_HISTORY:]
    return answer


assistant = SupportAssistant(
    model=ask_lm_studio,
    audit=AuditLogger("logs/audit.jsonl"),
    queue=ReviewQueue("logs/review_queue.json"),
)

@app.route('/')
def index():
    """Main page with chat interface"""
    return render_template('index.html')

@app.route('/chat', methods=['POST'])
def chat():
    """Handle chat messages"""
    try:
        data = request.get_json()
        user_message = data.get('message', '').strip()
        
        if not user_message:
            return jsonify({'error': 'Message cannot be empty'}), 400
        
        # Load the context file
        context = load_context()
        
        # system prompt for this request (not saved in the cookie)
        g.system_message = {
                    "role": "system",
                    "content": (
                        f"You are Alex, a friendly and helpful customer service assistant for TechSupport Pro. "
                        f"IMPORTANT: When users say 'hey Alex', 'hello Alex', or similar greetings, "
                        f"they are addressing YOU as Alex, not introducing themselves as Alex. "
                        f"You should respond as Alex, not assume the user is named Alex. "
                        f"Answer questions clearly and offer assistance with a positive attitude. "
                        f"Your name is Alex, and you are the assistant. "
                        f"{SAFETY_RULES}"
                        f"\n\nCUSTOMER SERVICE CONTEXT:\n{context}\n\n"
                        f"Use this context to answer all customer service questions accurately. "
                        f"Always provide helpful, accurate information based on the context provided. "
                        f"If you don't know something specific, offer to connect them with the appropriate department."
                    )
                }
        
        # governance checks (PII masking, human review, audit log) are inside handle()
        reply = assistant.handle(user_message, channel="web")

        return jsonify({
            'response': reply.text,
            'status': 'success',
            'review_status': reply.status.value,
            'ticket': reply.ticket_id
        })
        
    except Exception as e:
        # do not show exception text to the user, it can contain internal details
        app.logger.error("chat error: %s", type(e).__name__)
        return jsonify({'error': 'Something went wrong, please try again later.'}), 500

@app.route('/clear', methods=['POST'])
def clear_chat():
    """Clear conversation history"""
    session.pop('history', None)
    return jsonify({'status': 'success', 'message': 'Chat history cleared'})

@app.route('/health')
def health_check():
    """Health check endpoint"""
    try:
        import requests
        response = requests.get(f"{LM_STUDIO_BASE_URL}/v1/models", timeout=5)
        if response.status_code == 200:
            return jsonify({'status': 'healthy', 'lm_studio': 'connected'})
        else:
            return jsonify({'status': 'unhealthy', 'lm_studio': 'disconnected'})
    except:
        return jsonify({'status': 'unhealthy', 'lm_studio': 'disconnected'})

if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5002)