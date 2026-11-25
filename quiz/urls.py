from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

urlpatterns = [
    path("", views.home, name="home"),
    path("login/", auth_views.LoginView.as_view(template_name="quiz/login.html", redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("chapter/<str:code>/", views.chapter_detail, name="chapter"),
    path("practice/<int:sub_id>/", views.practice, name="practice"),
    path("search/", views.search, name="search"),
    path("exam/new/", views.exam_new, name="exam_new"),
    path("exam/<int:pk>/", views.exam_take, name="exam_take"),
    path("exam/<int:pk>/result/", views.exam_result, name="exam_result"),
    path("history/", views.history, name="history"),
]
