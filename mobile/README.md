# SAS-Connect — application client (Expo)

Lecture seule : véhicules, avancement, fourchette de sortie (estimation), règlement, historique,
notifications push. Authentification plaque + téléphone + OTP.

```
npm install                    # après `make api-client`
cp .env.development .env       # EXPO_PUBLIC_API_URL = IP LAN de la machine qui sert l'API
npx expo start                 # Expo Go pour l'interface ; development build pour le push réel
```

- Jetons dans `expo-secure-store` via Zustand persisté (`src/store/auth.ts`) ; rotation du refresh
  token ; 401 → rafraîchissement → rejeu ; échec → écran de connexion.
- Bouton « Récupérer le code (dev) » sur l'écran OTP uniquement si `__DEV__` et
  `EXPO_PUBLIC_DEV_OTP_ENABLED=true` (l'API doit être en `APP_ENV=local` avec l'exposition activée).
- Push : permission demandée après la première connexion, jeton envoyé par `PUT /me/device`,
  appui sur la notification → écran du dossier. **Prérequis** : `extra.eas.projectId` dans
  `app.json`, identifiants FCM chargés dans le projet Expo (Android), development build
  (Expo Go ne prend plus en charge les notifications distantes sur Android depuis le SDK 53).
- Toutes les chaînes passent par `src/i18n/fr.json`.
