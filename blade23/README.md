# Blade 23 — tudo no mesmo PC

O Sentinel usa filas em arquivos locais do executor. Configure todas as contas no mesmo PC, no mesmo servidor do Roblox e com acesso à mesma pasta de arquivos do executor. Não é necessário Python, `.bat`, endereço de servidor, convite ou teste de conexão entre computadores. Configurações remotas antigas são substituídas pelo modo local.

## Carregar e atualizar

Pare a versão anterior em **Config → Unload** ou reentre no jogo. Execute:

```lua
loadstring(game:HttpGet("https://raw.githubusercontent.com/3213123213fefefefe/Nivenxide/main/blade23/loader.lua", true))()
```

A aba **blade 23** contém **Blade / Sigil**, **Rot** e **Filas**. A aba **Pontos do mapa** foi removida; a rota fixa existente permanece. Os controles antigos de conexão, rota, meta de dano, marcação de coleta e Cela XP ficam ocultos; suas funções foram preservadas internamente.

## Configurações, aliados e proteção

Todas as configurações da aba **blade 23** são salvas automaticamente por conta em `sentinel/.cache/blade23_settings_<UserId>.json`, verificadas a cada segundo e gravadas somente quando mudam. Também entram no **Save Config**, incluindo teclas e seleções de contas offline. O último salvamento automático é restaurado após o autoload de perfil, antes de liberar a inicialização dos bots. Carregar manualmente outro perfil aplica suas opções e atualiza o salvamento automático. Iniciar/Parar e os estados internos dos trabalhadores não são configurações e não ligam o bot por causa desse arquivo. A retomada autorizada após hop continua usando o mecanismo existente.

Contas com a versão atual do Sentinel carregada no mesmo PC são anunciadas automaticamente por arquivos locais em `sentinel/.cache/blade_local_clients/`, independentemente de estarem em uma fila, rodando XP/ROT ou aguardando no menu. O proximity check reconhece UserId, servidor e mapa; anúncios vencem após 8 segundos sem atualização e ficam inativos no Unload. Atualize todas as contas e use a mesma pasta de arquivos do executor. Pastas isoladas não permitem identificar os outros clientes; nesse caso, selecione as contas manualmente como aliados. A identificação automática é temporária e não altera sua lista permanente de aliados.

Na aba **Allies**, use a busca por nome/UserId e os botões paginados: `[+]` adiciona e `[-]` remove. Contas offline também aparecem. A lista é sincronizada a cada segundo entre as versões normal e Lite pela pasta compartilhada do executor, com registros por conta e remoções persistentes. Um perfil antigo não substitui a lista compartilhada durante a inicialização. Carregar manualmente um perfil aplica a lista desse perfil às outras contas. A identificação salva usa UserId. Aliados selecionados e **Alts** de ROT ficam excluídos da verificação de proximidade, inclusive com Ignore Friendly ativo. As listas preservam contas offline até você removê-las. Para configurar outra conta, use o perfil desejado nessa conta; cada conta mantém seu próprio último ajuste automático.

**Proximity Check**, **Skip Illusionist Server** e **Stay In Server** têm controles separados para Gaia e Khei. Com Stay In Server e uma ameaça configurada, o Sigil salva o progresso, encerra o trabalhador e vai ao menu no mesmo servidor. Aguarda **Play manual** e o personagem reaparecer antes de retomar a etapa salva. Ao retomar o XP, reaplica a espera de entrada da cela e dos mobs, preservando os contadores. **Parar Sigil** cancela a retomada pendente. A opção **Menu por Illusionist quando Super (Gaia)** pode solicitar esse menu mesmo sem Stay In Server. Em **Khei**, Proximity e Skip Illusionist não dependem do Allow hops da rota Gaia: Stay In Server ligado pede menu e Play manual; desligado aciona o hop existente. Em **Gaia**, o controle Allow hops continua sendo respeitado. Proximity igual a 0 desliga somente essa detecção por distância. O detector do bot mantém a tolerância inicial existente de cinco segundos ao iniciar o bot.

Skip Illusionist procura Observe na mochila/personagem, o marcador Observing ou o efeito MindMage existente; Observe na mochila pode ser reconhecido mesmo antes do personagem aparecer. Gaia mantém a exigência de Super para essa reação, e Khei usa sua própria opção. Aliados selecionados, alts e clientes locais reconhecidos continuam excluídos. A fuga automática em Danger não pode passar por cima de Stay In Server para disparar um hop. O retorno ao menu continua sujeito à liberação de Danger pelo fluxo existente do jogo.

O leaderboard conserva as funções anteriores e inicializa mesmo sem as APIs de introspecção. Linhas podem ser associadas por UserId, nome de usuário ou nome de personagem único; nomes ambíguos não são atribuídos a uma conta por palpite. A integração anterior com o executor permanece como alternativa. A apresentação efetiva precisa de teste no cliente.

## Controles e retomada (16/12/2026)

- **Iniciar / parar Sigil** permite configurar uma tecla. Para comandar várias receptoras, configure a mesma tecla e habilite **Atalho nas contas deste PC** em cada uma. Usa a pasta do executor; não inicia uma fornecedora ROT ativa e não repete comandos já consumidos.
- Após menu por proximidade, Play manual no mesmo ponto de espera do XP conserva a chegada a PE8. Um respawn distante continua exigindo a rota de aproximação. As verificações de entrada do farm e os contadores continuam ativos.
- O trecho de Khei até Valter ignora checkpoints de trajetos antigos e confirma cada ponto do túnel antes de avançar. A finalização mantém a etapa `finish` até sair da cama e chegar ao canto do spawn; a notificação não bloqueia o movimento nem adiciona duas esperas de menu antes da saída. Stay in Server permanece respeitado.
- **Force reset**, em Rot, para a fornecedora e solicita o reset independentemente da etapa ou da distância de P14. Há até três tentativas, restritas ao mesmo personagem; Parar/Unload cancela. A opção anterior de perder uma vida mantém suas próprias condições e confirmação de Lives.
- **Desligar 3D durante Rot Bot** atua enquanto a fornecedora roda. Os controles de renderização das duas edições são coordenados. A proteção temporária dos teleportes libera o limite para pelo menos 60 FPS e o 3D durante a operação, restaurando os limites depois, inclusive um limite externo de 15 FPS. Isso não assegura que um PC sobrecarregado alcance 60 FPS.
- A recuperação de posição verifica piso e espaço livre perto dos pontos de espera, do farm e dos trainers antes de corrigir uma conta abaixo do chão. Estar sobre a pilha de Shriekers não provoca essa correção.
- Uma configuração que falha ao carregar é tentada novamente e bloqueia o autosave/início com dados incompletos. **Settings → Blade settings → Recarregar configuracao automatica** repete a carga; um Load de perfil válido também libera o início.

Validação: 319 testes automatizados, com simulações Luau das funções reais, e compilação dos dois runtimes. Interface, física e comportamento do executor ainda precisam de validação dentro do Roblox.

## Sustentação no caminho de Khei (19/12/2026)

O deslocamento até Valter mantém uma sustentação vertical própria durante os tweens, as verificações de chegada e as esperas entre pontos. O fim de um tween nesse trecho não reativa Freefall. A atualização usa Heartbeat, inclusive com 3D desligado. Se um ponto ficar a mais de 8 studs após a confirmação, ele é repetido sem abandonar a sustentação nem entrar na espera de retorno ao spawn. O cursor pertence ao personagem atual; um respawn inicia novamente o percurso completo, sem aproveitar um checkpoint antigo. A interface mostra o ponto do túnel e as correções de chegada.

A sustentação permanece durante a conversa com Valter/espelho e é liberada ao trocar/morrer o personagem, parar o bot ou executar Unload. A limpeza restaura colisões e o estado anterior de Freefall. As outras rotas mantêm sua limpeza de movimento anterior.

Validação: 325 testes automatizados e compilação Luau das versões normal e Lite. Os testes novos cobrem espera entre tweens, repetição do ponto após rollback, parada/respawn, restauração das colisões e ausência de acúmulo de conexões. A física real do Roblox ainda precisa de teste no executor.

## Contas Blade / Sigil

Configure tudo antes de iniciar:

1. Escolha **Rots** ou **Quests**.
2. Escolha **Shriekers**, **Zombie Scrooms** ou **Automatic**.
3. Configure a velocidade, padrão **100**, e a quantidade mínima de Shriekers.
4. Para Rots, selecione em **Alts** as contas fornecedoras que serão entregues ao Bounty Officer.
5. Habilite Blatant Mode e clique **Iniciar Sigil**. O botão **Parar Sigil** interrompe a execução e libera as configurações.

As opções são registradas para a execução e ficam bloqueadas enquanto o bot roda. A retomada preserva o progresso individual; uma conta que já terminou uma etapa não refaz essa etapa automaticamente. Uma execução nova marca spawn em **Alana** antes da coleta. Não é preciso escolher uma fase de início na interface.

### Coleta e espada

A conta percorre P1 → P2 → PE3. PE3 é a espera da fila de coleta. Apenas a dona da vez entra em P4 e ativa AutoBagPickup com alcance de **50 studs**:

| Método | Suprimentos necessários |
| --- | --- |
| Rots | 100 Silver; sem poções |
| Quests | 660 Silver; 1 Liquid Wisdom, 1 Health Potion, 1 Ice Protection e 5 Tespian Elixir |

A coleta usa o Auto Bag do Sentinel para alcançar o Silver sem deslocar a conta até cada bolsa. As poções necessárias usam interação por toque dentro dos mesmos 50 studs.

Ao concluir, desativa a coleta, sai para P5 e libera a vaga. Compra a Bronze Sword local próxima de P5 e confirma a espada no inventário antes de continuar. Se a espada local não aparecer, aguarda; a compra não usa a loja distante de Santorini. A compra executa uma tentativa por vez, sem prender o personagem no ar, confirma o inventário e respeita intervalo de 3 segundos antes de tentar novamente.

Nos pontos de espera PE3, P4, P5, PE8, P9, P10, PG11, PE13 e P14, o bot desliga Flight, Better Flight e Noclip ao chegar, restaura a colisão e permite que a conta caia até o piso. A queda desde a coordenada elevada não dispara uma nova subida a cada atualização. Os deslocamentos usam seu próprio noclip temporário e liberam o tween e sua conexão ao terminar.

### XP

Shriekers usa P6 → P7 → PE8. PE8 é a espera do farm; uma conta downada espera recuperar antes de ir a P9. **Automatic** pode usar Zombie Scrooms quando sua vaga estiver disponível; **Zombie Scrooms** usa o farm original e dispensa a aproximação ao Shrine.

Antes de iniciar o combate com Shriekers, a conta exige a quantidade mínima configurada e todos os alvos da cela com HP cheio durante **3 segundos contínuos**. Essa checagem acontece apenas na entrada da sessão. O detector aceita a sobreposição do corpo de um mob com a borda da cela, com limite horizontal de 3 studs e tolerância vertical para mobs empilhados, e tolera arredondamento de até 0,05 HP. Isso não considera um hit de 8 como HP cheio. A linha PE8 informa quantidade na cela, mínimo, full HP, alvos fora da área e o dono de uma vaga ocupada. Uma reserva válida de Shriekers permite entrar mesmo com Danger ativo; as outras rotinas mantêm sua espera anterior. A conta passa por P9 e usa o ponto de ataque fixo da cela Necro:

- Posição: `(2268.965087890625, 62.999996185302737, 783.982666015625)`.
- Cantos: `(2272.9111328125, 62.99999237060547, 791.964599609375)` e `(2265.51806640625, 62.99999237060547, 776.548583984375)`.
- Mapa: `5208655184`.

O farm soma as quedas individuais de HP até **6.700 de dano com espada**, depois desequipa a arma, confirma **3 socos sem carregar mana** para desbloqueá-la e faz **600 de dano com socos de mana**, em sequências de quatro M1 após cada carga até aproximadamente 95% de mana. O alcance dos socos é de aproximadamente 5 studs. Curas atualizam a referência de HP sem somar nem subtrair do contador. Os contadores de espada, socos sem mana (um por M1 confirmado, mesmo atingindo vários mobs) e dano com mana são salvos por conta para retomada. O dano dos três socos iniciais não é somado à meta dos socos de mana. A confirmação de carga em 95% é capturada antes de soltar a mana e da espera de liberação; a queda passiva nesse intervalo não cancela a sequência. O bot espera o marcador Charge desaparecer antes dos quatro M1 e respeita o término de LightAttack entre eles. Auto Charge, Snap Train e Train Climb cedem o controle durante os socos normais e a sequência de mana; a liberação também solta G caso a carga tenha começado pelo teclado. Os três socos normais continuam exigindo um M1 com dano confirmado por soco. Eles aguardam até dois segundos para a espada sair e até dois segundos para o marcador Charge desaparecer; uma falha libera o controle da mana e permite nova tentativa sem zerar hits confirmados. Se a conta sair do ponto de ataque, tenta voltar andando ao ponto quando piso e trecho direto estão livres. Essa recuperação não repete a checagem de HP cheio durante o farm. Sem alvo visível no alcance de 5 studs, a interface informa o motivo da espera.

A mira procura atingir o maior número de alvos dentro do alcance estimado, usando a direção e pequenos ajustes de posição na cela. A geometria é uma estimativa; a eficácia física deve ser conferida no jogo.

Ao concluir, sai por P10 e espera o Danger desaparecer antes de avançar. A vaga de XP só é liberada após sair do local de farm.

### Orderly e treino

**Rots:** PG11 executa a marcação de spawn em **Renova Town**, sem lançar Gate. A conta segue P12 → PE13, espera sua vez e só então entra em P14. O Master troca automaticamente pela fila. O mínimo de Shriekers usa o valor atual configurado na interface, inclusive na retomada; cada participante verifica seu próprio mínimo. Após **16 entregas confirmadas**, avança para o treino e libera a próxima receptora. Cada entrega tem uma transação própria, armada assim que o colo é confirmado, antes de caminhar ao NPC. A deduplicação é por entrega: a mesma personagem pode gerar novos Rots depois de uma nova coleta válida. O contador exige a liberação do colo estável por 0,5 segundo e uma confirmação: **Jailed** nessa vítima, ou o retorno positivo específico do NPC junto com a remoção/substituição do personagem da vítima. Essa alternativa cobre wipe/rejoin rápido em que a receptora não observa a tag. A frase sozinha, a queda do colo sozinha ou um respawn sozinho não contam. A confirmação aguarda até 12 segundos, sem buscar outra vítima nesse intervalo. Eventos repetidos e replays do diálogo não somam novamente a mesma transação. Quatro entregas de cada uma de quatro vítimas podem somar 16 mesmo quando uma vítima reutiliza seu personagem. Uma entrega pendente fica preservada durante a pausa por menu para ser resolvida na retomada. O progresso parcial é salvo em cada entrega e retomado na mesma execução; a interface diferencia a contagem da etapa (0–16) do total histórico. O botão de zerar total fica bloqueado com bots, fila ou entrega ativos. Contagens antigas não são corrigidas por estimativa.

**Quests:** usa a sequência existente de missões e poções. O treino de Warrior compra apenas **Pommel Strike**, **Action Surge** e **Plate Training** com Alfric, com limite persistente de três compras confirmadas, considerando também skills já obtidas. Respostas de pagamento duplicadas no mesmo diálogo são bloqueadas antes do envio. Se faltar Silver, Orderly ou XP, permanece no trainer, coleta Silver próximo e tenta novamente após 15 segundos. Não refaz a estalagem e a viagem entre cada tentativa. Em Castle Sanctuary, visita Draug logo após marcar spawn, usa o diálogo existente e confirma a conversa antes de ir a Jagen. Aguarda a compra e a confirmação da skill Ultra de Jagen e segue diretamente à finalização ou a Ya'alda/Khei, conforme a opção existente. A rota Blade/Sigil não carrega mana nem espera Mana Dash depois da Ultra. Retomadas antigas removem os marcadores dessa espera, preservando o progresso e o farm de socos de mana. A rota Blade não desvia para o day farm em Santorini antes dessa compra.

## Escolher a etapa manualmente

Em **blade 23 → Blade / Sigil**, clique **Parar Sigil**, aguarde a rotina terminar, selecione **Etapa ao iniciar (manual)** e clique **Iniciar Sigil**. A troca é aplicada somente nesse clique; carregar configurações ou retomar após menu/hop não aplica uma nova escolha automaticamente. Após uma inicialização bem-sucedida, o seletor volta para **Resume**. Se a inicialização falhar, a escolha permanece disponível para tentar novamente.

As opções são início em Alana/coleta, compra da espada, XP de espada e socos, saída do XP/espera de Danger, Orderly por Rots ou Quests, skills de Warrior/Sigil e Draug/Ultra com Jagen. **Khei - retomar sequencia** exige que a conta já esteja em Khei; as etapas Gaia exigem o mapa Gaia.

A escolha preserva dano/XP, socos confirmados, Rots, skills e o runId salvos. Uma parte já concluída pode avançar automaticamente. Ela não concede XP, Silver, Orderly ou skills no jogo e não zera os contadores. As verificações reais dos NPCs continuam valendo. Para repetir todo o processo do zero, existe o botão separado Reset Progress.

Etapas avançadas não refazem a viagem inicial até Alana. Escolher o início em Alana refaz a vinculação dessa etapa. Base/super e Ultra não exigem configurar alts de Rot ou o controlador de treino de mana de etapas anteriores. A opção usa o mesmo identificador de configuração existente e participa do salvamento automático e Save Config.

## Contas fornecedoras de Rot

Na subaba **Rot**, habilite Blatant Mode, ajuste a retomada após rejoin e a tecla de parada e clique **Iniciar Rot**. Não inicie a progressão Sigil nessa mesma conta. O botão inicia o papel de fornecedora e não exige Master manual.

A preparação existente em Santorini/Shore 4 mantém as condições de Rot. Em Renova, a fornecedora espera em `(-2085.454589844, 609.353881836, -754.801147461)`. A vítima escolhe qualquer outro jogador vivo e livre a até 6 studs na horizontal de P14, com tolerância de 12 studs na altura. A identificação vem dos personagens presentes no servidor e funciona mesmo quando a receptora está em outro PC, sem registro compartilhado ou Master manual. Vítimas conhecidas do Rot Bot no mesmo PC são excluídas. Enquanto a pessoa carrega outra conta, está downada ou fora do ponto, as fornecedoras aguardam. Por presença não é possível ler a contagem de 16 Rots do outro PC: a receptora deve sair do ponto quando terminar. A progressão Blade / Sigil normalmente faz isso ao seguir ao treino.

A vítima usa o voo temporário existente do Sentinel para chegar ao Master e só se downa quando está próxima e a receptora continua livre. A receptora anda até a conta downada, carrega e entrega no Bounty Officer de Renova usando o pathfinder existente. Após a entrega, prioriza a alt selecionada downada e livre mais próxima, sem voltar primeiro a P14 se já houver outra vítima pronta. Contas já presas, carregadas ou na fila de receptoras são ignoradas. Ter contado uma entrega anterior não exclui uma alt que voltou a estar downada e livre para uma nova coleta. Se não houver vítima pronta, retorna a P14 para permitir a aproximação das fornecedoras. Uma tentativa de coleta que falha dá meio segundo de prioridade às outras vítimas elegíveis. Durante a aproximação, uma vítima pronta significativamente mais próxima pode substituir o alvo anterior. O Carry usa intervalo de 0,3–1,5 segundo conforme o ping, com confirmação consultada a cada 0,05 segundo; uma troca de personagem cancela a tentativa. O diálogo de entrega pode encerrar assim que a prisão da vítima e a liberação do colo forem observadas. O contador continua exigindo a estabilização de 0,5 segundo e não usa a frase do NPC como confirmação. A fornecedora executa wipe/respawn antes do rejoin. A retomada pressiona Play antes de iniciar a preparação, inclusive quando o menu já contém um personagem provisório. A opção de retomada usa o loader do GitHub após a troca de servidor; o executor precisa oferecer `queue_on_teleport` ou `queueteleport` e permitir a execução após a troca.

Use **Parar Rot Bot e cancelar retomada** ou a tecla configurada, padrão **F8**, para interromper e cancelar a retomada.

## Filas e pontos

**Filas** mostra a dona da coleta, os participantes, suas etapas, pontos de espera, contadores de XP e o turno de Rot. A coordenação usa arquivos locais; executores com pastas isoladas não enxergam a mesma fila.

O arquivo `routes/Blade.json` preserva os 14 pontos enviados. A automação usa essas coordenadas, velocidade padrão 100 e coleta de 50 studs; não aplica as outras opções de TrinketBot do JSON.

| Ponto | Ação |
| --- | --- |
| P1–P2 | Aproximação em Alana |
| PE3 | Espera da coleta |
| P4 | Coleta de Silver e poções |
| P5 | Compra da espada local |
| P6–P7 | Aproximação ao Shrine |
| PE8 | Espera do farm de XP |
| P9 | Entrada da cela |
| P10 | Saída e espera de Danger |
| PG11 | Marcar spawn em Renova, sem Gate |
| P12 | Aproximação em Renova |
| PE13 | Espera da receptora |
| P14 | Receptora ativa para Rots |

A remoção da aba de gravação de pontos não apaga arquivos de pontos existentes nem muda `routes/Blade.json`.

## Estabilidade durante a execução

O loop principal cede pelo menos 0,1 segundo após cada etapa, incluindo as etapas legadas de Ultra/Khei, mesmo quando uma falha de movimento ou personagem ausente retorna imediatamente. Isso limita tentativas sem espera no mesmo frame.

No hook de `coroutine.wrap`, executores que oferecem `debug.getinfo(...).nups` e `debug.getupvalue` usam metadados e leitura individual, evitando criar uma tabela com todas as variáveis capturadas a cada função nova. O caminho anterior permanece como compatibilidade quando essas APIs não existem ou falham. O cache conserva apenas a decisão por até um segundo, usa chaves fracas e tem limite de 512 entradas. A inspeção tem trava por coroutine para não entrar recursivamente no próprio hook. CoreGui/CorePackages e CoreScripts continuam seguindo a função original. O descarregamento continua restaurando os hooks.

A busca de funções do leaderboard é serializada também na inicialização, percorre lotes de até 64 entradas ou 2 ms antes de ceder e termina quando a interface é destruída ou o script é descarregado. Ela não força uma coleta completa de lixo. O salvamento automático de preferências e a atualização de presença local impedem novas execuções enquanto a chamada anterior ao executor ainda está pendente.

As opções e as rotinas de XP, mana, ROT, skills, movimentação e segurança foram preservadas nesta revisão. As opções existentes de economia de GPU em segundo plano também continuam disponíveis. Uso baixo de CPU/GPU, isoladamente, não distingue essa economia de um travamento real. As correções tratam caminhos identificados no código; não comprovam estabilidade do Roblox/Potassium com três clientes.

## Validação

O runtime passou pela compilação Luau. Os testes verificam as coordenadas e a interface, filas locais, coleta e limites por método, espera inicial de HP cheio, contagem com cura, espada seguida de socos, carga de mana, saída por P10, turnos de P14, bloqueios das fornecedoras e wipe antes do rejoin. Também verificam pouso, mil atualizações sem nova subida, tentativas de compra com falha e confirmação de inventário, e coleta sem aproximação às bolsas.

Para executar os testes de rota com o CLI oficial Luau instalado:

```sh
LUAU_BIN=/caminho/para/luau python3 -m unittest discover -s tests -p test_route14.py -v
```

As máscaras de nomes do Esc, StatGui e leaderboard aplicam mudanças fora dos eventos de Text/Image. Duas filas FIFO, uma para a máscara local/menu e outra para o scramble do leaderboard, coalescem trabalho por objeto; cada fila verifica o limite de 32 atualizações ou 2 ms por frame. Eventos imediatos e diferidos não iniciam outra aplicação recursiva. Objetos destruídos saem da fila e perdem seus listeners; tarefas antigas não escrevem depois da limpeza. Um nome que contém o próprio username não cresce a cada evento. A descoberta inicial da interface continua em lotes de até 40 nós ou 2 ms. Abrir e fechar Esc rapidamente reutiliza um único worker, cuja espera não depende de RenderStepped.

Os testes simulam 200 reaberturas de Esc, eventos de texto imediatos e diferidos, conflito de escrita com a interface, 500 menus destruídos, filas com objetos removidos e leituras que cedem, além de chamadas lentas/recursivas do executor. Também verificam a inspeção individual com cache, a busca do leaderboard em lotes e tentativas de etapas legadas que retornam imediatamente.

Os testes usam trechos reais do runtime com serviços simulados. Movimentação física, hitboxes, diálogos e o fluxo completo com várias contas ainda precisam de teste dentro do jogo.

## Diagnóstico de RAM na execução

O loader bloqueia outro carregamento enquanto a mesma instância está carregando ou ativa. Para atualizar, use Unload antes. O descarregamento restaura os hooks iniciais após limpar os recursos das funcionalidades e remove o evento de respawn; chamadas repetidas de Unload não repetem a limpeza.

**Settings → Diagnostico Blade 23 → Copiar diagnostico de RAM** copia um relatório local com executor, etapas de inicialização, memória Lua, memória total do cliente quando as APIs estão disponíveis e nomes das opções ativas. O histórico mantém no máximo 64 amostras, com atualização de 5 segundos após carregar. O relatório não é enviado automaticamente.

Se o Roblox fechar antes de abrir a interface, o último registro está em `sentinel/.cache/blade23_ram_diagnostic.json`. Antes de carregar novamente o bot, copie esse registro pelo executor:

```lua
setclipboard(readfile("sentinel/.cache/blade23_ram_diagnostic.json"))
```

Os testes simulam 100 ciclos de instalação e remoção de hooks, falha parcial, execução duplicada, histórico limitado e Unload reentrante. Eles não medem o pico real de RAM do Roblox ou do executor.

### Spawn em Khei e entrega de ROT com FPS baixo

Ao marcar spawn em Khei, a progressão procura chão firme e espaço livre ao lado do innkeeper, incluindo suporte nos quatro cantos da posição escolhida. Mantém a posição durante o diálogo, zera o impulso de queda e restaura a colisão antes de liberar o movimento. A limpeza também ocorre se o diálogo lançar um erro. Se não houver piso seguro, não tenta pousar naquele ponto. A progressão não executa o reset deliberado usado em Gaia; o sacrifício exigido na Spire permanece.

A entrega de ROT aproxima a conta do Bounty Officer, espera o movimento assentar e dá mais tempo para respostas do servidor. A navegação usa também MoveToFinished para não perder a chegada entre frames a 15 FPS, e libera caminhos e conexões ao terminar ou recalcular. A contagem continua exigindo confirmação de entrega.

Validação: compilação Luau e 117 testes de regressão simulados, incluindo falta de chão no inn, interrupção do diálogo, recuperação sobre mobs, vítima diferente da escolhida e prisão confirmada após mais de 12 segundos. Ainda é necessário conferir a física e as respostas reais no jogo.

Em servidor lagado, o diálogo de ROT termina assim que recebe a mensagem positiva do Officer. Se o diálogo falhar com a vítima ainda carregada e sem evidência de entrega, a próxima tentativa fica disponível após 0,5 s, sem a espera extra de 12 s. Uma resposta positiva ou prisão já detectada mantém a espera pela confirmação e soltura; o contador não presume entregas. As outras conversas mantêm o comportamento anterior.

O pickup identifica a vítima pelos marcadores replicados de quem carrega/é carregado ou pela ligação física entre os personagens. Com marcadores booleanos, considera apenas uma nova vítima próxima, descartando quem já estava carregado antes da tentativa. Se houver ambiguidade, aguarda a identificação sem reenviar Carry. Isso evita atribuir a prisão à alt inicialmente escolhida quando outra foi pega. Uma resposta positiva do Officer ou sinal de prisão permanece pendente se o prazo de confirmação expirar; só conta após a confirmação da vítima e a soltura estável.

A coleta encadeia até quatro entregas confirmadas no mesmo worker, com uma passagem de frame e nova checagem de Stop, turno e meta de 16 antes de cada vítima. A confirmação mantém evidência de prisão e soltura estável por 0,1 s (amostras a cada 0,05 s). Ao receber a resposta positiva, solicita o fechamento imediatamente. Enquanto aguarda a prisão e a soltura, acompanha o diálogo e pode repetir o pedido de saída no máximo uma vez a cada 0,5 s. A próxima coleta só começa quando InDialogue desaparecer; essa espera não cria tarefas adicionais. A atualização da lista visual fica limitada a uma vez por segundo e não roda enquanto o carrier está ocupado.

Com Stay in Server ativo no mapa atual, as saídas automáticas de Blade/Sigil por erro, morte, moderador e hop direto passam pelo menu manual. Uma etapa em execução preserva o progresso e retoma depois de Play manual; um término normal fica parado. A terminação central respeita a mesma regra. O reinício da vítima ROT após wipe é a exceção: com retomada habilitada, faz rejoin no servidor das receptoras, usa Play e reinicia as quests. Fora desse reinício, as ações de menu do fornecedor continuam aguardando Play manual. Gaia e Khei continuam com opções independentes. Stay desligado mantém o comportamento anterior.

### Opção 23

O modo **23 funciona somente em Gaia** (place 5208655184), mesmo que esteja salvo como ligado ao entrar em Khei. Aliados já gravados na lista continuam salvos.

Na aba Blade 23, o toggle **23** salva automaticamente como aliados os jogadores atuais e quem entrar depois. Aliados adicionados permanecem na lista salva ao desligar a opção. O toggle é salvo no autosave e no Save Config, e fica fixo durante a execução.

Com 23 ativo, a receptora não exige seleção em Alts: na etapa ROT, procura o downado livre mais próximo em até 30 studs, excluindo ela mesma, personagens já carregados/presos e contas na fila de receptoras. A vítima com função explícita de fornecedora continua sendo fornecedora. Permanecem a entrega no Officer de Renova, a confirmação individual e a meta de 16. Desligado, o fluxo usa a seleção manual de Alts.

A coleta ROT adapta o intervalo de nova tentativa ao ping (0,3–1,5 s), com no máximo quatro envios por tentativa. A primeira coleta continua imediata e a confirmação é consultada a cada 0,05 s. Se Carried aparecer na vítima após o comando antes de Grabbing aparecer na receptora, aguarda até 8 s sem reenviar Carry; uma vítima já carregada antes de tentar continua excluída. O XP mantém a fila de uma conta por vaga de Shriekers/Scrooms, full HP só na entrada e 3 s de estabilização.

A vítima de ROT mantém a prisão registrada mesmo se o tag Jailed desaparecer por replicação. Cancela o voo ao ser presa, pede reset e só libera a ida ao ponto depois de detectar outro personagem vivo, com root e sem Jailed, estável por 0,5 s. O prazo antigo de 20 s não libera mais o mesmo avatar para voar; reset sem resposta é tentado novamente no máximo a cada 3 s. Stop conserva a pendência para a próxima retomada.

### Recuperação da posição nos Shriekers

A conta continua dando M1 quando sobe nos Shriekers: a altura não interrompe o ataque nem exclui alvos da estimativa horizontal de mira. Ao subir, recalcula a mira a partir da posição atual sem escolher um ponto no chão apenas para descer. Isso vale para espada, os três socos normais e os socos de mana. Alcance horizontal e paredes continuam limitando a mira; o XP só aumenta com o dano observado no HP dos mobs, nunca pela estimativa de alcance.

Se sair horizontalmente da região de ataque, ainda tenta voltar andando por pontos seguros dentro da cela. A recuperação preserva o progresso de XP e não repete a checagem inicial de HP cheio.

### Estabilidade e fechamento do diálogo de ROT

O ROT pula a espera de silêncio anterior à abertura da conversa; as outras conversas mantêm o intervalo padrão. Respostas pendentes que estavam dormindo deixam de enviar escolhas ou saídas depois que a conversa termina ou é cancelada. Isso evita uma resposta antiga interferir no próximo NPC. A contagem ainda exige confirmação da vítima e soltura, sem presumir ROT por fechar o diálogo.

A trava da coleta agora abrange também a atualização da lista de alts. Uma falha interna libera a trava e só é tentada novamente após 1 s. Notificações de ROT têm limite global de uma por segundo e de uma a cada 5 s para a mesma mensagem consecutiva, sem acumular histórico. A lista de receptoras reutiliza uma única leitura por até 0,5 s, não faz leituras concorrentes e ignora arquivos de contas ausentes do servidor.

Os testes simulam saída perdida e fechamento atrasado a 15 FPS, respostas duplicadas, callbacks suspensos após cancelamento, atualização da lista cedendo a execução, falhas temporárias de arquivos e repetição de erros. Eles não identificam por si só a causa de um crash nativo do Roblox ou do executor.

### Reinício automático da vítima após wipe

Com **Retomar fornecedor apos hop/rejoin** ligado, o ciclo é: concluir o wipe → confirmar vidas positivas do personagem novo → preparar o loader na fila de teleporte → rejoin no mesmo servidor das receptoras → Play automático → Santorini → Brom → reset/deslocamento → Fir → Renova → fornecer ROT novamente.

Esse reinício pós-wipe passa pelo rejoin mesmo com Stay in Server ligado. As reações de segurança e proximidade mantêm o menu manual. Se a confirmação de vidas demorar, vier ausente, ou o rejoin falhar, a vítima permanece na fase de reinício e tenta novamente; não volta a esperar uma receptora em Renova sem refazer as quests. Started/InProgress não são tratados como sucesso: falhas, ausência de resposta e teleporte que nunca termina permitem nova tentativa. As conexões são liberadas ao terminar a tentativa, e F8/Parar interrompe a espera.

A retomada é enfileirada antes do pedido de rejoin e não é removida/recriada a cada evento do mesmo teleporte. A descoberta aceita `queueteleport`, `queue_on_teleport`, `queueonteleport` e os aliases disponíveis de Syn/Fluxus. Se o executor não conseguir preparar a retomada, o status mostra o motivo e a vítima espera, sem sair para um servidor onde ficaria sem o bot.

Os testes simulam vidas ausentes por 40 s, rejoin recusado, Started seguido de falha, Started sem conclusão, Stop durante a espera, Play com replicação atrasada e reinício do caminho completo. O teleporte e a execução real da fila do executor ainda precisam de validação dentro do jogo.

### Unload e renovação de vida da vítima

O Unload pela tecla é acionado uma vez por pressão e executado fora do callback de teclado. Para os bots registrados antes da limpeza de Maid, hooks e interface; a limpeza global cleardrawcache do executor foi removida, mantendo a remoção dos desenhos pertencentes ao script. Isso reduz conflitos durante o descarregamento; não comprova a resolução de um crash nativo do executor.

Na subaba Rot há um botão **Perder 1 vida perto de P14 (vitima)** e a opção salva **Perder vida se esperar muito por ROT**, desligada por padrão, com espera de 15 a 600 segundos (padrão 120). Só age na fornecedora ativa a até 20 studs de P14, fora do colo e da jail. Aguarda Danger antes de pedir a morte, usando o down existente para tentar preparar essa condição. Não trata um reset comum como perda de vida: acompanha a redução do contador do servidor e não envia outra morte no mesmo personagem. Uma entrega reinicia a espera. A perda efetiva e a renovação das condições de ROT precisam ser verificadas no jogo.

### Seleção das fornecedoras e proximity específico de ROT

**Selecionar Alts fornecedoras** atualiza a lista do servidor mesmo com o ROT parado. Selecione as contas antes de iniciar o Sigil/ROT; as opções permanecem fixas durante a execução. Uma retomada passa a considerar a seleção atual da interface, sem recuperar uma lista vazia de uma configuração antiga. O modo 23 continua opcional.

Na subaba **Rot**, o slider salvo **ROT Proximity Check (0 desliga)** define um alcance de 0 a 2.000 studs, independente de ProgProximity/ProgKheiProximity do Blade. Exclui aliados, alts selecionadas e clientes reconhecidos nos arquivos deste PC. Essa identificação local depende de as instâncias compartilharem a mesma pasta de arquivos do executor. Como o modo 23 torna todos aliados, eles também não acionam o proximity. Há tolerância de 5 s após iniciar/retomar para receber os anúncios locais.

Com **Stay in Server** do mapa ligado, uma ameaça pausa o ROT, aguarda os trabalhadores atuais terminarem, entra no menu quando o jogo permite e só retoma depois de **Play manual** e do personagem reaparecer. A vítima preserva o checkpoint Santorini/Brom/reset/deslocamento/Fir/Renova/coleta/wipe, sem refazer quests já concluídas. A receptora preserva a entrega pendente e a contagem/fila; quando integra a progressão Blade, utiliza a pausa dessa progressão. A fila não pode religar o ROT enquanto aguarda Play. F8/Parar/Unload cancelam a retomada. Sem Stay, utiliza o hop existente e salva o checkpoint da vítima para a retomada.

### Controles de ida a Khei

**Auto Go To Khei** desligado impede o início automático, inclusive quando existe `khei_run` de uma execução antiga. Desligar a caixa também cancela uma tentativa automática em andamento. Uma retomada manual só é aceita após um hop autorizado pelo loader.

O botão **Go To Khei / Parar tentativa** funciona independentemente da caixa automática. Primeiro clique: para os bots ativos, espera os trabalhadores terminarem e tenta a passagem por Yaalda. Segundo clique: cancela a tentativa e suas respostas de diálogo pendentes. Não apaga o progresso confirmado de Gaia. Um teleporte já aceito pelo servidor pode concluir mesmo após o cancelamento local.

A espera alternativa de retorno ao menu agora cede execução e respeita Stop, em vez de repetir sem avançar o tempo. O cancelamento durante a conversa de um inn também libera o movimento sem pedir o reset que viria depois.

Validação adicional simulada: lista de alts com bot parado, seleção atual em configuração antiga, exclusão de aliados/clientes locais, alcance independente, pausa com trabalhador ainda ativo, Play manual, retomada por checkpoint, checkbox Khei desligado com estado salvo e cancelamento de respostas atrasadas. Física, UI e teleporte reais ainda precisam de validação no jogo.

### Salvamento verificado e recuperação de Unload/rejoin

O Save Config aguarda a aplicação das opções ao carregar um perfil e também grava imediatamente as preferências de Blade 23 da conta. Erros de leitura ou aplicação liberam a trava de carregamento, permitindo tentar novamente. O autosave continua verificando alterações uma vez por segundo, com somente uma gravação em andamento. Unload salva as opções antes de parar os bots; a preparação de hop/rejoin também força essa gravação, inclusive se o loader já estiver enfileirado.

As gravações exigem `writefile` e `readfile`: escrevem e conferem uma cópia `.pending`, preservam o último arquivo válido em `.bak` e conferem novamente o arquivo principal. Uma escrita recusada ou truncada não aparece como sucesso. Ao carregar, um principal inválido permite recuperar a cópia pendente válida ou o backup. Os arquivos atuais continuam compatíveis e cada conta mantém seu `blade23_settings_<UserId>.json`. Excluir um perfil também exclui suas cópias de recuperação.

Unload agora continua limpando os demais recursos quando um callback ou conexão dá erro. A limpeza não cancela a própria coroutine antes de terminar, libera a sessão depois de limpar a interface e não apaga a referência de uma instância mais nova. As tarefas de retomada do Sigil e do fornecedor ROT aguardam a configuração efetivamente pronta e são canceladas pelo unload, em vez de acordarem após um prazo fixo com opções incompletas.

O loader verifica uma interface ativa, além da identificação da sessão. Flags antigas de carregamento, interface já destruída e rejoin no mesmo JobId com novo DataModel permitem recuperação. Um carregamento sem avanço de etapa por 90 segundos é cancelado e libera uma nova execução do loader; a amostragem de diagnóstico não prolonga esse prazo. A interface não aguarda um Backpack antes de abrir no menu Play. O runtime também aceita a passagem de execução de loaders anteriores que tenham ficado em cache.

Validação: compilação Luau do runtime, loader e bibliotecas embutidas; 130 testes simulados, incluindo arquivos truncados, backup, callbacks que cedem execução, falhas de limpeza, salvamento concorrente, carregamento interrompido, cancelamento de retomada e recuperação de sessão. O comportamento real do executor e do teleporte precisa ser conferido dentro do Roblox; esses testes não demonstram a eliminação de crashes nativos.
