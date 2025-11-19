# Application de valorisation d'IRS (Flask)

Cette application Flask fournit une démonstration de valorisation d'un Interest Rate Swap (IRS) à l'aide de trois modèles de taux courts : **Vasicek**, **CIR** et **Hull-White (1 facteur)**. L'interface est en français et s'appuie sur des formules analytiques avec calibration automatique sur données historiques.

## Installation

1. Créez et activez un environnement virtuel Python 3
2. Installez les dépendances :
   ```bash
   pip install -r requirements.txt
   ```

**Note**: Pour un déploiement sur Vercel, matplotlib est optionnel. Si matplotlib n'est pas installé, l'application fonctionnera sans les graphiques de visualisation mais conservera toutes les fonctionnalités de calibration et de valorisation.

## Lancer l'application

```bash
python run.py
```

L'application démarre sur `http://127.0.0.1:5000/`

## Structure du projet

- `run.py` : point d'entrée Flask
- `quant/` : modules quantitatifs
  - `models.py` : modèles Vasicek, CIR, Hull-White
  - `irs_pricing.py` : valorisation de swaps
  - `curve.py` : courbe des taux zéro-coupon
  - `calibration.py` : calibration des modèles et import de données
  - `daily-treasury-rates.csv` : données historiques US Treasury (2022-2025)
- `app/` : routes Flask et templates
- `requirements.txt` : dépendances Python

## Fonctionnalités

### Page d'accueil (`/`)

- Description de l'application et liens vers la valorisation

### Page de valorisation (`/pricing`)

**Section 1 : Calibrage des modèles**

- Affichage de la courbe zéro-coupon (données US Treasury locales)
- Bouton "Calibrer les modèles"
- Résultats : paramètres calibrés (a, b, σ, r₀) pour chaque modèle
- Graphiques : courbe des taux et facteurs d'actualisation

**Section 2 : Valorisation du Swap**

- Saisie des paramètres : notionnel, échéance, fréquence, taux fixe
- Bouton "Valoriser le swap"
- Résultats pour les 3 modèles : bras flottant, bras fixe, valeur nette, taux par

## Modèles utilisés

- **Vasicek** : formule close pour P(0,T) = A(T)·exp(-B(T)·r₀)
- **CIR** : formule affine avec γ = √(a² + 2σ²)
- **Hull-White** : ajustement de convexité autour de la courbe initiale

## Calibration

- Utilise 100 observations historiques récentes
- Optimisation par moindres carrés sur les facteurs d'actualisation
- Gestion robuste des overflow et données manquantes

## Performance

- Page de chargement instantané
- Calibration seulement sur demande (~2-3 secondes)
- Interface réactive avec indicateurs de chargement

## Déploiement sur Vercel

Cette application est prête pour être déployée sur Vercel. Voir **DEPLOYMENT.md** pour les instructions détaillées.

### Déploiement rapide

1. Installez Vercel CLI:

   ```bash
   npm install -g vercel
   ```

2. Déployez:

   ```bash
   vercel
   ```

3. Production:
   ```bash
   vercel --prod
   ```

Les fichiers de configuration Vercel sont déjà inclus:

- `vercel.json` - Configuration Vercel
- `.vercelignore` - Fichiers exclus du déploiement
- `.gitignore` - Fichiers exclus de Git
