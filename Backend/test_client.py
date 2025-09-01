"""
Example test client for the FastAPI chatbot endpoints
"""
import asyncio
import aiohttp
import json
from typing import Dict, Any

class ChatbotTestClient:
    def __init__(self, base_url: str = "http://localhost:8000", token: str = None):
        self.base_url = base_url
        self.token = token
        self.session = None

    async def __aenter__(self):
        headers = {}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        
        self.session = aiohttp.ClientSession(
            headers=headers,
            connector=aiohttp.TCPConnector(limit=10)
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        if self.session:
            await self.session.close()

    async def get_chatbots(self) -> Dict[str, Any]:
        """Get all available chatbots"""
        async with self.session.get(f"{self.base_url}/chatbots/") as response:
            return await response.json()

    async def get_chatbot(self, chatbot_id: str) -> Dict[str, Any]:
        """Get specific chatbot details"""
        async with self.session.get(f"{self.base_url}/chatbots/{chatbot_id}") as response:
            return await response.json()

    async def send_message(
        self, 
        chatbot_id: str, 
        message: str, 
        session_id: str = None, 
        attachments: list = None
    ) -> Dict[str, Any]:
        """Send a message to a chatbot"""
        data = {
            "message": message,
            "session_id": session_id,
            "attachments": attachments or []
        }
        
        async with self.session.post(
            f"{self.base_url}/chatbots/{chatbot_id}/chat",
            json=data
        ) as response:
            if response.status == 200:
                return await response.json()
            else:
                error_text = await response.text()
                raise Exception(f"Error {response.status}: {error_text}")

    async def get_sessions(self, chatbot_id: str, limit: int = 20) -> Dict[str, Any]:
        """Get user's chat sessions"""
        async with self.session.get(
            f"{self.base_url}/chatbots/{chatbot_id}/sessions",
            params={"limit": limit}
        ) as response:
            return await response.json()

    async def get_messages(self, chatbot_id: str, session_id: str) -> Dict[str, Any]:
        """Get messages for a session"""
        async with self.session.get(
            f"{self.base_url}/chatbots/{chatbot_id}/sessions/{session_id}/messages"
        ) as response:
            return await response.json()

    async def delete_session(self, chatbot_id: str, session_id: str) -> Dict[str, Any]:
        """Delete a chat session"""
        async with self.session.delete(
            f"{self.base_url}/chatbots/{chatbot_id}/sessions/{session_id}"
        ) as response:
            return await response.json()

    async def get_available_models(self, chatbot_id: str) -> Dict[str, Any]:
        """Get available models"""
        async with self.session.get(
            f"{self.base_url}/chatbots/{chatbot_id}/models"
        ) as response:
            return await response.json()

    async def check_health(self, chatbot_id: str) -> Dict[str, Any]:
        """Check model service health"""
        async with self.session.get(
            f"{self.base_url}/chatbots/{chatbot_id}/health"
        ) as response:
            return await response.json()

    async def update_model(self, chatbot_id: str, model_name: str) -> Dict[str, Any]:
        """Update chatbot model"""
        async with self.session.put(
            f"{self.base_url}/chatbots/{chatbot_id}/model",
            params={"model_name": model_name}
        ) as response:
            return await response.json()

    async def get_stats(self, chatbot_id: str) -> Dict[str, Any]:
        """Get chatbot usage statistics"""
        async with self.session.get(
            f"{self.base_url}/chatbots/{chatbot_id}/stats"
        ) as response:
            return await response.json()


# Example usage
async def test_chatbot_interaction():
    """Example test function"""
    
    # Replace with your actual token and chatbot ID
    token = "your_jwt_token_here"
    chatbot_id = "your_chatbot_id_here"
    
    async with ChatbotTestClient(token=token) as client:
        try:
            # Get available chatbots
            print("Getting chatbots...")
            chatbots = await client.get_chatbots()
            print(f"Found {len(chatbots)} chatbots")
            
            # Check health
            print("Checking model health...")
            health = await client.check_health(chatbot_id)
            print(f"Health status: {health}")
            
            # Get available models
            print("Getting available models...")
            models = await client.get_available_models(chatbot_id)
            print(f"Available models: {models}")
            
            # Send a message
            print("Sending message...")
            response = await client.send_message(
                chatbot_id=chatbot_id,
                message="Hello! How are you today?"
            )
            print(f"Bot response: {response['message']}")
            session_id = response['session_id']
            
            # Send follow-up message
            print("Sending follow-up message...")
            response2 = await client.send_message(
                chatbot_id=chatbot_id,
                message="What can you help me with?",
                session_id=session_id
            )
            print(f"Bot response 2: {response2['message']}")
            
            # Get session messages
            print("Getting session messages...")
            messages = await client.get_messages(chatbot_id, session_id)
            print(f"Session has {len(messages)} messages")
            
            # Get stats
            print("Getting stats...")
            stats = await client.get_stats(chatbot_id)
            print(f"Usage stats: {stats}")
            
        except Exception as e:
            print(f"Error: {e}")


# Run the test
if __name__ == "__main__":
    asyncio.run(test_chatbot_interaction())

# Example of how to use in a web app (JavaScript fetch equivalent)
example_javascript = '''
// Example JavaScript code to interact with the API
async function sendMessage(chatbotId, message, sessionId = null) {
    const response = await fetch(`/chatbots/${chatbotId}/chat`, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json',
            'Authorization': `Bearer ${yourToken}`
        },
        body: JSON