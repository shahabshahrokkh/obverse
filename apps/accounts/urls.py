from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    # Auth
    path("register/", views.RegisterView.as_view(), name="register"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.LogoutView.as_view(), name="logout"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("password/change/", views.PasswordChangeView.as_view(), name="password_change"),
    # Addresses
    path("addresses/", views.AddressListView.as_view(), name="address_list"),
    path("addresses/add/", views.AddressCreateView.as_view(), name="address_create"),
    path("addresses/<int:pk>/edit/", views.AddressUpdateView.as_view(), name="address_update"),
    path("addresses/<int:pk>/delete/", views.AddressDeleteView.as_view(), name="address_delete"),
    path(
        "addresses/<int:pk>/set-default/",
        views.AddressSetDefaultView.as_view(),
        name="address_set_default",
    ),
    # Wholesale
    path(
        "wholesale/apply/",
        views.WholesaleApplicationCreateView.as_view(),
        name="wholesale_create",
    ),
    path(
        "wholesale/document/<int:pk>/",
        views.PrivateDocumentDownloadView.as_view(),
        name="wholesale_document_download",
    ),
]
