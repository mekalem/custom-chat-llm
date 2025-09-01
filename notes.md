# 1. Running app

opem terminal bash

```bash
cd omnibox-react
```
```bash
npm run dev
```

# 2. Setup

a. installing shadcn ui
```bash
npx shadcn@latest init
```

b. shortcut for layout
tsrafce

# 3. Important Notes
- next.js does server side rendering 
(fetch all requirement and render, browser does limited work, faster, but makes `usestate`
 not work so do `use client` top of page to make it client reder)

# 4. Other

## Architecture Overview
```
Frontend (React/Next.js) ↔ Backend (FastAPI/Python) ↔ Database (PostgreSQL)
                    ↓
            Authentication (Keycloak)
```

## 2. Database Setup

### docker-compose.yml
```yaml
version: '3.8'

services:
  postgres:
    image: postgres:15
    container_name: chatbot_postgres
    environment:
      POSTGRES_DB: chatbot_platform
      POSTGRES_USER: chatbot_user
      POSTGRES_PASSWORD: chatbot_password
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./init.sql:/docker-entrypoint-initdb.d/init.sql

  keycloak:
    image: quay.io/keycloak/keycloak:23.0
    container_name: chatbot_keycloak
    environment:
      KEYCLOAK_ADMIN: admin
      KEYCLOAK_ADMIN_PASSWORD: admin
      KC_DB: postgres
      KC_DB_URL: jdbc:postgresql://postgres:5432/keycloak
      KC_DB_USERNAME: keycloak_user
      KC_DB_PASSWORD: keycloak_password
    ports:
      - "8080:8080"
    depends_on:
      - postgres
    command: start-dev
    volumes:
      - ./keycloak/themes:/opt/keycloak/themes

  redis:
    image: redis:7-alpine
    container_name: chatbot_redis
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data

volumes:
  postgres_data:
  redis_data:
```

### init.sql
```sql
-- Create keycloak database
CREATE DATABASE keycloak;
CREATE USER keycloak_user WITH PASSWORD 'keycloak_password';
GRANT ALL PRIVILEGES ON DATABASE keycloak TO keycloak_user;

-- Create main application database
CREATE DATABASE chatbot_platform;
CREATE USER chatbot_user WITH PASSWORD 'chatbot_password';
GRANT ALL PRIVILEGES ON DATABASE chatbot_platform TO chatbot_user;

-- Connect to chatbot_platform database
\c chatbot_platform;

-- Create initial chatbot configurations
INSERT INTO chatbots (id, name, description, color, icon, features, custom_fields, system_prompt, model_config, is_active) VALUES
('support', 'Customer Support', 'General customer support chatbot', 'blue', 'MessageCircle', 
 '{"fileUpload": true, "voiceInput": false, "customForms": true, "dragDrop": true}',
 '[{"type": "select", "name": "priority", "label": "Priority", "options": ["Low", "Medium", "High"]}, {"type": "text", "name": "ticket_id", "label": "Ticket ID", "placeholder": "Enter ticket ID"}]',
 'You are a helpful customer support agent. Be professional, empathetic, and solution-focused.',
 '{"model": "gpt-3.5-turbo", "temperature": 0.7, "max_tokens": 1000}',
 true),
 
('sales', 'Sales Assistant', 'Sales and product inquiry chatbot', 'green', 'TrendingUp',
 '{"fileUpload": false, "voiceInput": true, "customForms": true, "dragDrop": false}',
 '[{"type": "select", "name": "budget", "label": "Budget Range", "options": ["<$1K", "$1K-$5K", "$5K-$10K", "$10K+"]}]',
 'You are a sales assistant focused on helping customers find the right products and solutions.',
 '{"model": "gpt-3.5-turbo", "temperature": 0.8, "max_tokens": 1000}',
 true),
 
('technical', 'Technical Support', 'Technical documentation and troubleshooting', 'purple', 'Code',
 '{"fileUpload": true, "voiceInput": false, "customForms": true, "dragDrop": true}',
 '[{"type": "text", "name": "system_info", "label": "System Info", "placeholder": "OS, Browser, Version"}, {"type": "select", "name": "category", "label": "Category", "options": ["Bug Report", "Feature Request", "Documentation"]}]',
 'You are a technical support specialist. Provide detailed, accurate technical assistance.',
 '{"model": "gpt-4", "temperature": 0.5, "max_tokens": 1500}',
 true);
```