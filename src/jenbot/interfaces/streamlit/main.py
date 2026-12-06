import yaml
import uuid
import datetime
from pathlib import Path
import base64

import streamlit as st

from audiograb.audio_recorder import AudioRecorder
from sttjenerator.models import registry

from jenbot.core.orchestrator import Orchestrator
from jenbot.storage import queries


st.markdown("""
<style>
    .stSidebar div.stButton > button {
        background-color: None;
        color: white;
        border: None;
        border-radius: 8px;
        padding: 0px 15px;
        align-items: left;

    }
    .stSidebar div.stButton > button > div:nth-child(1) {
        justify-content: left;
    }

    stSidebar div.stButton > button:hover {
        background-color: #444444;
        border-color: #888888;
        color: white;
    }
</style>
""", unsafe_allow_html=True)



def render_message(message, artifacts):
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

        for artifact in artifacts:
            if artifact["message_id"] != message["message_id"]:
                continue

            img_bytes = Path(artifact["path"]).read_bytes()
            img_b64 = base64.b64encode(img_bytes).decode()

            st.markdown(
                f"""
                <a href="data:image/jpg;base64,{img_b64}" target="_blank">
                    <img src="data:image/jpg;base64,{img_b64}" width="200">
                </a>
                """,
                unsafe_allow_html=True,
            )
        

### config
with open("configs/core.yaml", 'r') as stream:
    core_config = yaml.safe_load(stream)

with open("configs/interface.yaml", 'r') as stream:
    interface_config = yaml.safe_load(stream)

if "renaming_conversation" not in st.session_state:
    st.session_state.renaming_conversation = None

if "new_conversation_title" not in st.session_state:
    st.session_state.new_conversation_title = None

if "active_conversation_id" not in st.session_state:
    st.session_state.active_conversation_id = "New Chat"

if "requested_conversation_id" not in st.session_state:
    st.session_state.requested_conversation_id = st.session_state.active_conversation_id

number_of_messages = 100


### set up

@st.cache_resource
def load_orchestrator(core_config):
    return Orchestrator(core_config)
orchestrator = load_orchestrator(core_config)

if "conversations" not in st.session_state:
    st.session_state.conversations = (
        orchestrator.conversation_manager.get_conversation_ids()
    )

conversation_changed = (
    st.session_state.requested_conversation_id != st.session_state.active_conversation_id
)

if ("messages" not in st.session_state) or conversation_changed:

    st.session_state.active_conversation_id = st.session_state.requested_conversation_id

    messages = orchestrator.conversation_manager.get_recent_messages(
        st.session_state.active_conversation_id,
        number_of_messages
    )
    if not messages:
        messages = []
    st.session_state.messages = messages

if ("artifacts" not in st.session_state) or conversation_changed:
    st.session_state.artifacts = orchestrator.storage_manager.data_connection.execute(
        queries.get_conversation_artifacts(),
        (st.session_state.active_conversation_id,)
    )




### render
conversation_title = next(
    (
        conversation["conversation_title"]
        for conversation in st.session_state.conversations
        if conversation["conversation_id"] == st.session_state.active_conversation_id
    ),
    "New Chat"
)


st.title(conversation_title)

def set_new_conversation_title(conversation):
    new_title = st.session_state[
        f"new_conversation_title_{conversation["conversation_id"]}"
    ]
    orchestrator.conversation_manager.rename_conversation(
        new_title,
        conversation["conversation_id"]
    )
    conversation["conversation_title"] = new_title
    st.session_state.renaming_conversation = None

with st.sidebar:

    st.markdown("## Jenbot")

    if st.sidebar.button("New Chat", key=f"New Chat", use_container_width=True):
        st.session_state.requested_conversation_id = "New Chat"
        st.rerun()

    st.markdown("### 💬 Chats")

    conversation_text = st.empty()

    for conversation in st.session_state.conversations:
        conversation_id = conversation["conversation_id"]
        conversation_title = conversation["conversation_title"]
        count = conversation["message_count"]
        is_active = st.session_state.active_conversation_id == conversation_id

        
        if st.session_state.renaming_conversation == conversation_id:
            col1, col2, col3 = st.columns([4, 1, 1])
            with col1:
                key = f"new_conversation_title_{conversation_id}"
                if key not in st.session_state:
                    st.session_state[key] = conversation_title
                new_title = st.text_input(
                    "Rename conversation",
                    label_visibility="collapsed",
                    key=key,
                    on_change=set_new_conversation_title,
                    args=(conversation,)
                )
            with col2:
                if st.button("✓", key=f"btn_{conversation_id}_accept"):
                    set_new_conversation_title(conversation)
                    st.rerun()
            with col3:
                if st.button(":material/close:", key=f"btn_{conversation_id}_close"):
                    st.session_state.renaming_conversation = None
                    st.rerun()
        else:
            col1, col2 = st.columns([5, 1])
            with col1:
                label = f"{'▶ ' if is_active else ''}{conversation_title} ({count})"
                if st.button(label, key=f"btn_{conversation_id}", use_container_width=True):
                    st.session_state.requested_conversation_id = conversation_id
                    st.session_state.renaming_conversation = None
                    st.rerun()
            with col2:
                if st.button("🖉", key=f"btn_{conversation_id}_rename"):
                    st.session_state.renaming_conversation = conversation_id
                    st.rerun()


# Display chat messages from history on app rerun
for message in st.session_state.messages:
    render_message(message, st.session_state.artifacts)


def conversation_exists(conversation_id, conversations):
    return any(conversation["conversation_id"] == conversation_id for conversation in conversations)


if prompt := st.chat_input("Say something"):

    if not conversation_exists(
        st.session_state.active_conversation_id,
        st.session_state.conversations
    ):
        new_conversation_metadata = orchestrator.create_conversation()
        st.session_state.requested_conversation_id = new_conversation_metadata["conversation_id"]
        st.session_state.active_conversation_id = new_conversation_metadata["conversation_id"]
        st.session_state.conversations.insert(
            0,
            {
                "conversation_id": new_conversation_metadata["conversation_id"],
                "conversation_title": new_conversation_metadata["conversation_title"],
                "latest_message_ts": datetime.datetime.now().strftime("%Y%m%d%H%M%S"),
                "message_count": 0,
            }
        ) 

    with st.chat_message("user"):
        st.markdown(prompt)

    ### process input
    payload = {
        "conversation_id": st.session_state.active_conversation_id, 
        "content": prompt,
        "source": "web",
    }
    response = orchestrator.process(payload)



    st.session_state.messages.append({
        "role": "user",
        "content": prompt,
        "message_id": response["user_message_id"],
    })
    st.session_state.messages.append({
        "role": "assistant",
        "content": response["content"],
        "message_id": response["bot_message_id"],
    })
    if response["artifacts"]:
        for artifact in response["artifacts"]:
            st.session_state.artifacts.append(artifact)
    render_message(
        {
            "role": "assistant",
            "content": response["content"],
            "message_id": response["bot_message_id"],
        },
        st.session_state.artifacts,
    )

    if st.session_state.active_conversation_id not in (
        [conversation["conversation_id"] for conversation in st.session_state.conversations]
    ):
        st.session_state.conversations.insert(
            0,
            {
                "conversation_id": st.session_state.active_conversation_id,
                "latest_message_ts": datetime.datetime.now().strftime("%Y%m%d%H%M%S"),
                "message_count": 2,
            }
        )   
    else: 
        for conversation in st.session_state.conversations:
            if conversation["conversation_id"] == st.session_state.active_conversation_id:
                conversation["message_count"] += 2
                conversation["latest_message_ts"] = datetime.datetime.now().strftime("%Y%m%d%H%M%S")
                break

        st.session_state.conversations = sorted(
            st.session_state.conversations, 
            key=lambda x: x['latest_message_ts'],
            reverse=True,
        )
        st.rerun()
    

