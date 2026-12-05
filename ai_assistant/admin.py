from django.contrib import admin
from ai_assistant.models import AIChatMessage, AIChatSession

admin.site.register(AIChatSession)
admin.site.register(AIChatMessage)
