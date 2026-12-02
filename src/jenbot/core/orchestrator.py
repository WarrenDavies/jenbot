import textwrap

from jenerationutils.storage.storage_manager import StorageManager

from jenbot.storage.record_manager import RecordManager
from jenbot.core.intent_parser import IntentParser
from jenbot.core.conversation_manager import ConversationManager
from jenbot.tools.toolkit import Toolkit
from jenbot.chat.response_generator import ResponseGenerator
from jenbot.schemas.registry import REGISTRY as schema_registry

from jenbot.bots.registry import REGISTRY as bot_registry


class Orchestrator():
    """
    Manages the sequences of events, and the data flow, through the system.
    """
    def __init__(self, config):
        """
        Initialises the orchestrator.
        """
        self.intent_parser = IntentParser(config=config["router"])
        self.storage_manager = StorageManager(config, schema_registry=schema_registry)
        self.record_manager = RecordManager(self.storage_manager, config)
        self.conversation_manager = ConversationManager(self.storage_manager, self.record_manager)
        tools_config = config.get("tools")
        self.toolkit = Toolkit(tools_config)
        self.bot = self.load_bot(config)
        

    def load_bot(self, config):
        bot_name = config["bot"]["name"].lower()
        BotClass = bot_registry[bot_name]
        bot = BotClass(config["bot"], self.storage_manager, self.record_manager, self.conversation_manager)
        return bot


    def save_record(self, data, dataset_name):
        record, primary_key = self.record_manager.create_record(
            data,
            dataset_name
        )
        self.storage_manager.data_connection.append_data(dataset_name, record)
        return primary_key


    def process(self, message):
        message["role"] = "user"
        message_id = self.save_record(message, "messages")

        intent = self.intent_parser.get_intent(message["content"])
        intent["message_id"] = message_id
        intent["parameters"]["message"] = message
        intent_id = self.save_record(intent, "intent")
        tool_response = self.toolkit.use_tool(intent)

        if tool_response:
            tool_response_system_prompt = self.bot.create_tool_use_prompt(
                tool_response, message
            )
            self.save_record(tool_response_system_prompt, "messages")

        response = self.bot.generate(message)
        response["bot_message_id"] = self.save_record(response, "messages")
        response["user_message_id"] = message_id
        response["artifacts"] = []
        if (tool_response) and ("artifacts" in tool_response):
            for artifact in tool_response["artifacts"]:
                artifact["conversation_id"] = message["conversation_id"]
                artifact["message_id"] = response["bot_message_id"]
                self.save_record(artifact, "artifacts")
                response["artifacts"].append({
                    "message_id": artifact["message_id"],
                    "path": artifact["path"],
                })
        if message.get("source") not in ["api", "web"]:
            self.bot.speak(response["content"])

        return response


    def create_conversation(self):
        conversation_metadata = self.conversation_manager.create_conversation()
        return conversation_metadata