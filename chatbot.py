import json
from datetime import datetime
import random

class GabayDisasterChatbot:
    def __init__(self):
        """Initialize the Gabay disaster chatbot with its local knowledge base."""
        self.conversation_history = []
        self.knowledge_base = self._load_knowledge_base()
        self.user_context = {
            "location": None,
            "disaster_focus": None,
            "previous_topics": []
        }
        
    def _load_knowledge_base(self):
        """Load disaster knowledge specific to Pasig City from a structured dictionary."""
        return {
            "fire": {
                "definition": "An uncontrolled combustion that threatens lives, property, or the environment.",
                "safety_tips": [
                   "🚨 1. Evacuate immediately if you detect smoke, fire, or hear the fire alarm.",
                    "🌬️ 2. Stay low to the ground where air is clearer and cooler if there's smoke.",
                    "🔥 3. Test doors before opening - if hot to touch, find another exit route.",
                    "🚶‍♂️ 4. Use stairs instead of elevators during a fire emergency.",
                    "📞 5. Call the current official emergency hotline for fire assistance.",
                    "🚪 6. If trapped in a room, seal door cracks with wet cloths and signal for help from windows."
                ],
                "preparation": [
                    "🚨 Install smoke detectors on each floor of your home or office and test them monthly.",
                    "🗺️ Create a home evacuation plan with two exit routes from each room.",
                    "🔥 Keep a fire extinguisher accessible and learn how to use it properly.",
                    "📄 Store important documents in fireproof containers.",
                    "🏢 Familiarize yourself with your building's fire evacuation procedures.",
                    "📱 Save emergency contact numbers for Pasig City Fire Department in your phone."
                ],
                "causes": [
                    "⚡ Faulty electrical wiring and overloaded circuits",
                    "🍳 Unattended cooking equipment",
                    "🔥 Improper storage of flammable materials",
                    "🚬 Cigarette smoking",
                    "🕯️ Candles and open flames",
                    "<br>🔥🚨 Arson"
                ],
                "local_context": "Follow current instructions from local authorities and the fire service. This chatbot does not provide verified local incident reports or response information."
            },
            "typhoon": {
                "definition": " a powerful tropical cyclone that forms over the Northwest Pacific Ocean, typically bringing strong winds, heavy rain, and storm surges. It's similar to a hurricane but occurs in a different region.",
                "safety_tips": [
                        "🏠 Stay indoors during the typhoon and away from windows.",
                        "📻 Listen to local weather updates and emergency broadcasts.",
                        "🚶‍♀️ If evacuation is ordered, follow designated routes to the nearest evacuation center.",
                        "🌊 Avoid crossing flooded areas - just 6 inches of moving water can knock you down.",
                        "📱 Use text messages instead of calls to communicate as networks may be congested.",
                        "💼 Keep emergency supplies and important documents in waterproof containers."
                ],
                "preparation": [
                        "🌀 Secure loose objects outdoors that could be blown away or cause damage.",
                        "🌳 Trim trees and branches that could fall on your house.",
                        "🧰 Prepare an emergency kit with water, non-perishable food, first aid supplies, and medications.",
                        "🔋 Charge electronic devices and keep power banks ready.",
                        "💧 Store enough clean water for drinking and sanitation.",
                        "🚪 Know your official evacuation route and designated center."
                ],
                "signals": [
                    "Tropical Cyclone Wind Signals change with current PAGASA advisories. Check PAGASA for the latest signal and forecast."
                ],
                "local_context": "Check current PAGASA forecasts and local government advisories. This chatbot does not provide live warnings, evacuation orders, or verified local hazard information."
            },
            "flooding": {
                "definition": "The overflow of water onto normally dry areas in Pasig City, often caused by heavy rainfall, typhoons, or drainage issues.",
                "safety_tips": [
                    "🌊 Move to higher ground if flooding is imminent.",
                    "🚫🚗 Never walk or drive through floodwaters.",
                    "⚡💧 Be aware of electricity hazards - don't touch electrical equipment if wet or standing in water.",
                    "🧤👢 Wear protective clothing when moving through necessary floodwaters.",
                    "⚠️🌩️ Watch for fallen power lines, debris, and slippery surfaces.",
                    "💧🍽️🧼 Use clean water for drinking, cooking, and personal hygiene, or boil water if unsure."
                ],
                "preparation": [
                    "🗺️📍 Confirm local flood risks and warning systems with local authorities.",
                    "📦⚡ Store valuable items and electrical appliances above potential flood levels.",
                    "🧰💊 Prepare an emergency kit with medications, important documents, and supplies.",
                    "🌧️📢 Monitor PAGASA weather updates and Pasig City alerts during rainy season.",
                    "🥫🍞 Keep emergency food that requires no refrigeration or cooking.",
                    "🚪🗺️ Have an evacuation plan ready and learn official evacuation routes."
                ],
                "flood_levels": [
                    "Flood alert levels and affected areas change. Check current PAGASA and local government advisories."
                ],
                "local_context": "Check current PAGASA forecasts and local government advisories. This chatbot does not provide live flood warnings, evacuation orders, or verified local hazard information."
            }
        }

    def format_emergency_info(self, info_type):
        """Avoid returning unverified operational contacts or facility listings."""
        return (
            "This deployment has no verified emergency contact or facility directory. "
            "Check current official Pasig City and national emergency-service sources. "
            "Do not rely on this chatbot for emergency dispatch or evacuation decisions."
        )

    def personalize_response(self, response, disaster=None):
        if random.random() < 0.35:
            response = "For general preparedness, " + response
        if random.random() < 0.2:
            response += "\nCheck current official advisories for local instructions."
        return response

    def detect_intent(self, question):
        """Detect the user's intent based on the question."""
        question = question.lower()
        
        # Information category intents
        if any(term in question for term in ["contact", "number", "phone", "call", "hotline"]):
            return "emergency_contacts"
            
        if any(term in question for term in ["evacuation", "shelter", "center", "where to go"]):
            return "evacuation_centers"
            
        if any(term in question for term in ["hospital", "medical", "healthcare"]):
            return "hospitals"
            
        # Add specific intent detection for police stations
        if any(term in question for term in ["police", "cops", "law enforcement", "station"]):
            return "police_stations"
        
        if any(term in question for term in ["fire fighter", "bumbero", "station"]):
            return "fire_stations"
            
        # Disaster specific intents
        for disaster in self.knowledge_base:
            if disaster in question:
                # Safety during disaster
                if any(term in question for term in ["what to do", "how to", "safety", "protect", "during"]):
                    return f"{disaster}_safety"
                    
                # Preparation before disaster
                if any(term in question for term in ["prepare", "get ready", "before", "preparation", "prevent"]):
                    return f"{disaster}_preparation"
                    
                # Definition/explanation of disaster
                if any(term in question for term in ["what is", "define", "what's a", "explain", "description"]):
                    return f"{disaster}_definition"
                    
                # Local context for disaster
                if any(term in question for term in ["pasig", "local", "area", "city", "specific"]):
                    return f"{disaster}_local"
                    
                # General information about the disaster
                return f"{disaster}_general"
                
        # General help intent
        if any(term in question for term in ["help", "assist", "guidance", "support"]):
            return "general_help"
            
        # App information intent
        if any(term in question for term in ["app", "gabay", "application", "mobile"]):
            return "app_info"
            
        # Couldn't determine intent
        return "unknown"

    def get_answer(self, question):
        """Get answer using context-aware processing with Claude-like responses."""
        # Check for special commands
        if question.lower() in ["help", "commands"]:
            return self.get_help_message()
            
        if question.lower() in ["exit", "quit", "bye"]:
            return "exit"
            
        # Store the question in history
        self.conversation_history.append({"role": "user", "message": question, "time": datetime.now().strftime("%H:%M:%S")})
        
        # Detect user intent
        intent = self.detect_intent(question)
        
        # Handle information category intents
        if intent == "emergency_contacts":
            response = self.format_emergency_info("emergency_contacts")
            self._store_response(response)
            return response
            
        if intent == "evacuation_centers":
            response = self.format_emergency_info("evacuation_centers")
            self._store_response(response)
            return response
            
        if intent == "hospitals":
            response = self.format_emergency_info("hospitals")
            self._store_response(response)
            return response
        
        if intent == "police_stations":
            response = self.format_emergency_info("police_stations")
            self._store_response(response)
            return response
        
        if intent == "fire_stations":
            response = self.format_emergency_info("fire_stations")
            self._store_response(response)
            return response
            
        if intent == "app_info":
            response = ("Gabay is a web prototype with general fire, typhoon, and flood preparedness guidance. "
                       "It does not provide verified emergency contacts, live alerts, dispatch assistance, or "
                       "confirmed evacuation locations. Check current official sources and do not rely on the "
                       "prototype for emergency decisions.")
            response = self.personalize_response(response)
            self._store_response(response)
            return response
            
        # Handle disaster specific intents
        if "_" in intent:
            disaster, aspect = intent.split("_", 1)
            
            if disaster in self.knowledge_base:
                # Update user context
                self.user_context["disaster_focus"] = disaster
                if disaster not in self.user_context["previous_topics"]:
                    self.user_context["previous_topics"].append(disaster)
                
                if aspect == "safety":
                    tips = self.knowledge_base[disaster]["safety_tips"]
                    response = f"General safety tips for {disaster}:\n\n"
                    
                    # Add numbered tips in a conversational format
                    for i, tip in enumerate(tips, 1):
                        response += f"{i}. {tip}<br>"
                        
                    response += "\nThese are general tips, not live local instructions. Follow current official advisories and emergency-service directions."
                    
                    response = self.personalize_response(response, disaster)
                    self._store_response(response)
                    return response
                    
                elif aspect == "preparation":
                    preps = self.knowledge_base[disaster]["preparation"]
                    response = f"General preparation steps for {disaster}:\n\n"
                    
                    for i, prep in enumerate(preps, 1):
                        response += f"{i}. {prep}\n"
                        
                    response += "\nThis is general preparedness information. Confirm location-specific risks and instructions with local authorities."
                    
                    response = self.personalize_response(response, disaster)
                    self._store_response(response)
                    return response
                    
                elif aspect == "definition" or aspect == "general":
                    response = f"{disaster.capitalize()} is {self.knowledge_base[disaster]['definition']}\n\n"
                    
                    # Add more comprehensive information
                    if disaster == "fire":
                        response += "Fires can spread rapidly. Common causes include: <br>"
                        response += "<br> ".join(self.knowledge_base[disaster]["causes"][:-1]) + ", and " + self.knowledge_base[disaster]["causes"][-1] + "."
                    elif disaster == "typhoon":
                        response += "For current tropical cyclone warnings, check PAGASA advisories:<br>"
                        for signal in self.knowledge_base[disaster]["signals"]:
                            response += f"<strong>&nbsp;&nbsp;&nbsp;&nbsp;{signal}</strong><br>"
                    elif disaster == "flooding":
                        response += "Flood alert levels and affected areas can change: "
                        response += " ".join(self.knowledge_base[disaster]["flood_levels"]) + "."
                    
                    response = self.personalize_response(response, disaster)
                    self._store_response(response)
                    return response
                    
                elif aspect == "local":
                    response = f"In Pasig City's specific context: {self.knowledge_base[disaster]['local_context']}"
                    response = self.personalize_response(response, disaster)
                    self._store_response(response)
                    return response
        
        # Handle general help intent
        if intent == "general_help":
            response = ("The Gabay prototype provides general fire, typhoon, and flood preparedness guidance. "
                       "Its incident records, facility directory, weather information, and emergency contacts "
                       "may be incomplete or unverified. For an active emergency, contact official local "
                       "emergency services and follow current government advisories.")
            
            response = self.personalize_response(response)
            self._store_response(response)
            return response
        
        disaster = self.user_context.get("disaster_focus")
        if disaster in self.knowledge_base:
            response = (
                f"I don't have a specific answer to that, but for {disaster} in Pasig City: "
                f"{self.knowledge_base[disaster]['local_context']} Ask me about safety, "
                "preparation, or emergency contacts for more guidance."
            )
        else:
            response = (
                "I couldn't match that question to the guidance I have. I can offer general "
                "fire, typhoon, and flood safety or preparation tips, but this deployment has "
                "no verified emergency contact or facility directory."
            )
        self._store_response(response)
        return response
    
    def _store_response(self, response):
        """Store the chatbot's response in conversation history."""
        self.conversation_history.append({"role": "assistant", "message": response, "time": datetime.now().strftime("%H:%M:%S")})
    
    def get_help_message(self):
        """Return help information about using the chatbot."""
        help_message = """
Welcome to the Gabay Disaster Assistant for Pasig City!

I can help you with:

🚨 **Emergency Information**
- This deployment has no verified emergency contact or facility directory
- Follow current official instructions for emergency contacts and evacuation locations

🔥 **Fire Emergencies**
- General fire safety and preparation tips

🌀 **Typhoon Response**
- General typhoon safety and preparation tips
- Check PAGASA for current warning signals and forecasts

🌊 **Flood Management**
- General flood safety and preparation tips
- Check PAGASA and local authorities for current warnings

Examples of questions you can ask:
- "What should I do during a fire in Pasig City?"
- "How do I prepare for flooding?"
- "How do I prepare for typhoon season?"
- "What are the emergency contact numbers?"
- "Where can I find current official advisories?"

Type 'exit' or 'quit' to end our conversation.
"""
        return help_message
        
    def save_conversation(self, filename="gabay_chat_history.json"):
        """Save the conversation history to a file."""
        with open(filename, 'w') as f:
            json.dump(self.conversation_history, f, indent=2)
        return f"Conversation saved to {filename}"


def run_chatbot():
    """Run the interactive Gabay disaster chatbot."""
    chatbot = GabayDisasterChatbot()
    
    print("🌍 Gabay Disaster Assistant for Pasig City")
    print("I'm here to help with information about fire, typhoon, and flooding emergencies.")
    print("Type 'help' for more information or 'exit' to quit.")
    
    try:
        while True:
            user_input = input("\nYou: ")
            
            if not user_input.strip():
                continue
                
            response = chatbot.get_answer(user_input)
            
            if response == "exit":
                print("👋 Thank you for using Gabay Disaster Assistant. Saving conversation history...")
                chatbot.save_conversation()
                print("Stay safe in Pasig City!")
                break
                
            print(f"Gabay: {response}")
            
    except KeyboardInterrupt:
        print("\n\nChatbot session ended. Saving conversation history...")
        chatbot.save_conversation()
        print("Stay safe in Pasig City!")


if __name__ == "__main__":
    run_chatbot()