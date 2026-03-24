from django.db import models

# Create your models here.


class Document(models.Model):
    filename = models.CharField(max_length=255, unique=True)
    extracted_text = models.TextField(blank=True)
    embedded = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.filename
