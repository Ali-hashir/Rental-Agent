"""LLM service using Groq with function calling."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, Optional

from groq import AsyncGroq
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from .prompts import SYSTEM_PROMPT, GREETING_PROMPT, ERROR_PROMPT
from .tools import TOOL_DEFINITIONS, execute_tool

logger = logging.getLogger(__name__)


@dataclass
class Message:
    """A message in the conversation."""
    role: str  # "user" or "assistant"
    content: str
    tool_calls: Optional[list[dict]] = None
    tool_results: Optional[list[dict]] = None


@dataclass
class ConversationContext:
    """Maintains conversation state for a session."""
    session_id: str
    messages: list[Message] = field(default_factory=list)
    lead_name: Optional[str] = None
    lead_phone: Optional[str] = None
    current_unit_id: Optional[str] = None
    
    def add_user_message(self, content: str) -> None:
        self.messages.append(Message(role="user", content=content))
        
    def add_assistant_message(
        self,
        content: str,
        tool_calls: Optional[list[dict]] = None,
        tool_results: Optional[list[dict]] = None,
    ) -> None:
        self.messages.append(Message(
            role="assistant",
            content=content,
            tool_calls=tool_calls,
            tool_results=tool_results,
        ))
        
    def get_history_for_llm(self, limit: int = 10) -> list[dict]:
        """Get conversation history formatted for OpenAI-compatible API."""
        history = []
        for msg in self.messages[-limit:]:
            history.append({
                "role": msg.role,
                "content": msg.content,
            })
        return history


def _create_openai_tools() -> list[dict]:
    """Convert our tool definitions to OpenAI function calling format."""
    tools = []
    for tool_def in TOOL_DEFINITIONS:
        tools.append({
            "type": "function",
            "function": {
                "name": tool_def["name"],
                "description": tool_def["description"],
                "parameters": tool_def["parameters"],
            }
        })
    return tools


class GroqAgent:
    """LLM agent using Groq with function calling."""
    
    def __init__(self):
        self.client = AsyncGroq(api_key=settings.groq_api_key)
        self.model = settings.groq_model
        self.tools = _create_openai_tools()
        
    async def generate_greeting(self) -> str:
        """Generate an initial greeting for a new call."""
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": GREETING_PROMPT},
                ],
                temperature=0.7,
                max_tokens=150,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Error generating greeting: {e}")
            return "Hello! Welcome to our rental service. How can I help you find your perfect home today?"
            
    async def generate_error_response(self) -> str:
        """Generate a response when an error occurs."""
        try:
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": ERROR_PROMPT},
                ],
                temperature=0.7,
                max_tokens=100,
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            logger.error(f"Error generating error response: {e}")
            return "I'm sorry, I had a small hiccup. Could you please repeat that?"
    
    async def process_message(
        self,
        user_message: str,
        context: ConversationContext,
        db: AsyncSession,
    ) -> str:
        """
        Process a user message and return the agent's response.
        
        Handles function calling automatically, executing tools as needed.
        """
        context.add_user_message(user_message)
        
        try:
            # Build messages with history
            messages = [{"role": "system", "content": SYSTEM_PROMPT}]
            messages.extend(context.get_history_for_llm(limit=8))
            
            # Call Groq
            response = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                tools=self.tools,
                tool_choice="auto",
                temperature=0.7,
                max_tokens=256,
            )
            
            assistant_msg = response.choices[0].message
            tool_calls_made = []
            tool_results = []
            
            # Handle tool calls if present
            while assistant_msg.tool_calls:
                # Process each tool call
                tool_messages = []
                
                for tool_call in assistant_msg.tool_calls:
                    tool_name = tool_call.function.name
                    try:
                        arguments = json.loads(tool_call.function.arguments)
                    except json.JSONDecodeError:
                        arguments = {}
                    
                    logger.info(f"Executing tool: {tool_name} with args: {arguments}")
                    tool_calls_made.append({"name": tool_name, "arguments": arguments})
                    
                    # Execute the tool
                    result = await execute_tool(tool_name, arguments, db)
                    tool_results.append({"name": tool_name, "result": result})
                    
                    # Update context with any extracted information
                    self._update_context_from_tool_result(context, tool_name, arguments, result)
                    
                    # Add tool result to messages
                    tool_messages.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(result),
                    })
                
                # Add assistant message with tool calls
                messages.append({
                    "role": "assistant",
                    "content": assistant_msg.content or "",
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            }
                        }
                        for tc in assistant_msg.tool_calls
                    ]
                })
                
                # Add tool results
                messages.extend(tool_messages)
                
                # Get next response
                response = await self.client.chat.completions.create(
                    model=self.model,
                    messages=messages,
                    tools=self.tools,
                    tool_choice="auto",
                    temperature=0.7,
                    max_tokens=256,
                )
                assistant_msg = response.choices[0].message
            
            # Extract final text response
            assistant_message = assistant_msg.content or ""
            assistant_message = assistant_message.strip()
            
            # Clean any leaked function call syntax from the text
            assistant_message = self._clean_response_text(assistant_message)
            
            if not assistant_message:
                assistant_message = await self.generate_error_response()
            
            # Save to context
            context.add_assistant_message(
                assistant_message,
                tool_calls=tool_calls_made if tool_calls_made else None,
                tool_results=tool_results if tool_results else None,
            )
            
            return assistant_message
            
        except Exception as e:
            logger.error(f"Error processing message: {e}")
            error_response = await self.generate_error_response()
            context.add_assistant_message(error_response)
            return error_response
    
    def _update_context_from_tool_result(
        self,
        context: ConversationContext,
        tool_name: str,
        arguments: dict,
        result: dict,
    ) -> None:
        """Update conversation context based on tool results."""
        if tool_name == "create_booking":
            if result.get("success"):
                context.lead_name = arguments.get("lead_name")
                context.lead_phone = arguments.get("lead_phone")
                context.current_unit_id = arguments.get("unit_id")
        elif tool_name == "search_units":
            units = result.get("units", [])
            if units:
                # Remember the first recommended unit
                context.current_unit_id = units[0].get("id")
    
    def _clean_response_text(self, text: str) -> str:
        """Remove any leaked function call syntax from response text."""
        import re
        
        # Remove <function=...>...</function> syntax
        text = re.sub(r'<function=[^>]*>[^<]*</function>', '', text)
        
        # Remove <function=...>{...}</function> with JSON
        text = re.sub(r'<function=[^>]*>\{[^}]*\}</function>', '', text)
        
        # Remove standalone function calls like: <function=search_units>{"area": "..."}</function>
        text = re.sub(r'<function=\w+>.*?</function>', '', text, flags=re.DOTALL)
        
        # Remove any remaining <function...> tags
        text = re.sub(r'</?function[^>]*>', '', text)
        
        # Clean up extra whitespace
        text = re.sub(r'\s+', ' ', text).strip()
        
        return text


# Singleton instance
_agent: Optional[GroqAgent] = None


def get_agent() -> GroqAgent:
    """Get the singleton agent instance."""
    global _agent
    if _agent is None:
        _agent = GroqAgent()
    return _agent
