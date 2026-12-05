from django.contrib import admin
from doubts.models import Doubt, DoubtReply, LiveDoubtSession, LiveSessionRegistration

admin.site.register(Doubt)
admin.site.register(DoubtReply)
admin.site.register(LiveDoubtSession)
admin.site.register(LiveSessionRegistration)
