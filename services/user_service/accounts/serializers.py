from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from rest_framework import serializers
from rest_framework.validators import UniqueValidator
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import User


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'role']


class RegisterSerializer(serializers.ModelSerializer):
    email = serializers.EmailField(
        validators=[UniqueValidator(queryset=User.objects.all(), lookup='iexact')]
    )
    password = serializers.CharField(write_only=True)
    # people can't make themselves admin or gate staff
    role = serializers.ChoiceField(
        choices=[User.Role.ATTENDEE, User.Role.ORGANIZER],
        default=User.Role.ATTENDEE,
    )

    class Meta:
        model = User
        fields = ['id', 'username', 'email', 'password', 'role']

    def validate(self, data):
        user = User(username=data['username'], email=data['email'])
        try:
            validate_password(data['password'], user)
        except ValidationError as error:
            raise serializers.ValidationError({'password': error.messages})
        return data

    def create(self, data):
        # create_user hashes the password for us
        return User.objects.create_user(**data)


class LoginSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        # other services read the role from the token
        token['role'] = user.role
        token['email'] = user.email
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        data['user'] = UserSerializer(self.user).data
        return data
