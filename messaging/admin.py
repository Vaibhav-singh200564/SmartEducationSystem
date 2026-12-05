from django.contrib import admin
from messaging.models import Conversation, DirectMessage

admin.site.register(Conversation)
admin.site.register(DirectMessage)
