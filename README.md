# Bot da Guilda - Conquest of Azeroth

Bot Discord para procurar membros da guilda por combinação de tags/roles.

## Comandos

### `/procurar`
Disponível para membros.

Exige pelo menos 2 filtros:
- `classe`
- `role`
- `conteudo`

Exemplos:
- `/procurar classe:Venomancer role:Tank`
- `/procurar classe:Venomancer conteudo:Mythic+`
- `/procurar role:Healer conteudo:Raids`
- `/procurar classe:Venomancer role:Tank conteudo:Mythic+`

O bot menciona apenas membros que possuem TODAS as roles selecionadas.

### `/membros`
Disponível para Administradores e Oficiais.

Aceita 1, 2 ou 3 filtros e lista os membros sem fazer ping.

### `/tags`
Disponível para Administradores e Oficiais.

Permite que a administração altere manualmente as tags de um membro.

## Roles

Por padrão, o bot espera estas roles:

### Classes
- Venomancer
- Stormbringer

Edite `CLASSES` em `bot.py` e coloque todas as classes que sua guilda utiliza.

### Funções
- DPS
- Tank
- Healer
- Support

### Conteúdo
- Raids
- Mythic+
- Leveling
- PvP

Os nomes precisam ser exatamente iguais aos nomes das roles no Discord.

## Permissão de Oficial

O código considera como Oficial qualquer membro que possua uma role chamada:

- `Officer`
- `Oficial`
- `Officers`
- `Officers BR`

Administradores do Discord sempre têm acesso.

Se sua role de oficial tiver outro nome, altere `officer_names` em `bot.py`.

## Instalação

1. Instale Python 3.11 ou mais recente.
2. Abra um terminal na pasta do bot.
3. Crie um ambiente virtual:
   `python -m venv .venv`
4. Ative-o.
5. Instale as dependências:
   `pip install -r requirements.txt`
6. Copie `.env.example` para `.env`.
7. Coloque o token do bot e o ID do servidor no `.env`.
8. Configure o bot no Discord Developer Portal.
9. Execute:
   `python bot.py`

## Importante: Member Intent

No Discord Developer Portal, abra:

Bot -> Privileged Gateway Intents

e ative:

- Server Members Intent

O bot precisa disso para procurar membros do servidor.

## Permissões do bot

O bot precisa de:

- View Channels
- Send Messages
- Use Slash Commands
- Manage Roles

A role do bot precisa ficar ACIMA das roles que ele irá adicionar/remover.

Não dê Administrator ao bot se não for necessário.

## Segurança

Nunca publique o conteúdo do `.env`.
O token do bot é uma credencial secreta. Se ele for exposto, regenere-o no Developer Portal.
