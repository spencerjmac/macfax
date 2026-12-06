from django.urls import path

from .views import FavoritesView, FavoriteTeamView

urlpatterns = [
    path("", FavoritesView.as_view(), name="favorites"),
    path("<slug:team_slug>/", FavoriteTeamView.as_view(), name="favorite-team"),
]
