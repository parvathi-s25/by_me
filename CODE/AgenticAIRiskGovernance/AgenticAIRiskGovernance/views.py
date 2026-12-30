from django.shortcuts import render
from users.forms import UserRegistrationForm
from users.governance.presentation import home_context


def index(request):
    template = 'users/UserHomePage.html' if request.session.get('loginid') else 'index.html'
    return render(request, template, home_context())

def AdminLogin(request):
    return render(request, 'AdminLogin.html', {})

def UserLogin(request):
    return render(request, 'UserLogin.html', {})


def UserRegister(request):
    form = UserRegistrationForm()
    return render(request, 'UserRegistrations.html', {'form': form})