# Alex - TechSupport Pro Customer Service Chatbot (with AI Governance)

Fork of [AjayKannan97/chatbot-with-LM-Studio](https://github.com/AjayKannan97/chatbot-with-LM-Studio).
Laboratory Work 7: added PII masking, human review, audit log, risk register,
governance policy and GitHub Actions checks. The original description of the bot is below.

## Step 1. Analysis of the original application

| Question | Original | After changes |
|---|---|---|
| How requests are processed | `web_app.py` route `/chat` (and loop in `chat.py`) takes `message` and appends it to the `messages` list | message goes to `SupportAssistant.handle()` from `app/assistant.py` first |
| Where the AI answer is created | `chat_with_lm_studio()` in `chat.py`, POST to LM Studio `/v1/chat/completions` | same function, called only for masked text and only if no human review is needed |
| What is sent to the model | system prompt with the whole `context.txt` + full history + original user text (emails, phones, passwords) | system prompt with safety rules + last masked messages inside `<customer_message>` tags |
| Risks found | raw PII to the model, system prompt asks to use customer name, bot can promise refunds, hardcoded `secret_key`, history in cookie over 4 KB, exception text shown to user, no logs, no tests | 10 risks in `governance/risk-register.csv` |

## What was changed

- `app/privacy.py` - masks passwords, emails, phones, card numbers, IIN
- `app/human_review.py` - rules for refunds, discounts, cancellations, legal, big amounts; status `PENDING_REVIEW`; ticket queue
- `app/audit_logger.py` - JSONL audit log with hash chain, no secrets or raw text
- `app/assistant.py` - connects all checks, adds `[AI-generated]` label
- `web_app.py`, `chat.py` - use `SupportAssistant`, safety rules in the system prompt, no default secret key, smaller session, generic error message
- `governance/` - risk register and policy
- `tests/` - unit tests for each control + integration test for the Flask app
- `.github/workflows/governance-checks.yml` - runs on every push and pull request

## Run governance checks

```
pip install -r requirements.txt
python -m unittest -v
python -m app.demo
python scripts/check_governance_artifacts.py
```

`python -m app.demo` works without LM Studio (offline FAQ model) and shows masking, human
review, blocked prompt injection and the audit log. `python -m app.demo -i` is interactive mode.
Logs are written to `logs/audit.jsonl` and `logs/review_queue.json`.

To show that CI fails: in a new branch remove `PHONE` from `DEFAULT_DETECTORS` in
`app/privacy.py` and push. Step "3. PII protection tests" fails.

---

# Original README

A context-driven customer service chatbot that uses LM Studio to run local LLMs for technical support interactions. Available as both a command-line interface and a modern web application.

## Features

- Local LLM support via LM Studio
- No API costs or internet dependency
- Context-driven responses using `context.txt`
- Comprehensive technical support knowledge base
- Command-line interface for direct interaction
- Modern web interface with real-time chat
- Session management for conversation history
- Connection status monitoring
- Mobile-responsive design

## Setup

### 1. Install LM Studio

1. Download LM Studio from [https://lmstudio.ai/](https://lmstudio.ai/)
2. Install and launch LM Studio
3. Download a model from the LM Studio interface (recommended: Llama 2, Mistral, or similar)

### 2. Start LM Studio Server

1. In LM Studio, go to the "Local Server" tab
2. Click "Start Server" 
3. The server will start on `http://localhost:1234` by default

### 3. Install Python Dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure Environment (Optional)

Create a `.env` file in the project directory:

```
LM_STUDIO_BASE_URL=http://localhost:1234
LM_STUDIO_MODEL=default
```

## Usage

### Command Line Interface

1. Make sure LM Studio is running with a model loaded
2. Start the server in LM Studio
3. Run the chatbot:

```bash
python chat.py
```

### Web Interface

1. Make sure LM Studio is running with a model loaded
2. Start the web application:

```bash
# Option 1: Using the script
./run_web_app.sh

# Option 2: Manual start
source venv/bin/activate
python web_app.py
```

3. Open your browser and go to: http://localhost:5001
4. Start chatting with Alex through the web interface!

### Web Interface Features

- **Real-time Chat**: Instant messaging with Alex
- **Connection Status**: Visual indicator showing LM Studio connection
- **Session Management**: Conversations are maintained during your session
- **Clear Chat**: Reset conversation history with one click
- **Mobile Responsive**: Works great on phones and tablets
- **Typing Indicators**: Shows when Alex is thinking

## Troubleshooting

- **Connection Error**: Make sure LM Studio server is running on the correct port
- **Timeout Error**: The model might be too large for your hardware, try a smaller model
- **No Response**: Check that a model is loaded in LM Studio

## Model Recommendations

For best performance with this chatbot, try these models in LM Studio:
- Llama 2 7B Chat
- Mistral 7B Instruct
- Phi-2
- TinyLlama

## Configuration

You can modify the following parameters in the code:
- `temperature`: Controls randomness (0.0-1.0)
- `max_tokens`: Maximum response length
- `LM_STUDIO_BASE_URL`: Server address (default: http://localhost:1234)

## Files

- `chat.py` - Command-line chatbot
- `web_app.py` - Flask web application
- `templates/index.html` - Web interface template
- `context.txt` - Customer service knowledge base
- `run_web_app.sh` - Script to start web application
- `requirements.txt` - Python dependencies
- `README.md` - This documentation # chat-app

# chatbot-with-LM-Studio
