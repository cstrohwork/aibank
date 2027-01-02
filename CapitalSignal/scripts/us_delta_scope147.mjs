// US-only supplementary cache cohort. Frozen equals baseline for these paths.
// Rank by signed compressed size delta descending, then by CIK ascending.
import {calculate as prior,visible,bridge,availability,alignment,annualPath} from "./us_cash_scope136.mjs";
import {catalog} from "./us_cash_strip_scope121.mjs";
export {visible,bridge,availability,alignment,annualPath};
const revision="394303165a6b8099b5cf8972cb0fbe798fe449bc",version="cs227.us.delta.147.1",vintage="2026-12-23";
const scope={"start":785,"end":862,"denominator":862,"baseline":"b5457adbec3a48f4549bc3f2c39a6ebd20a67135","current":"d3045f58fb8f51751f544a5e166103bcbab8e00c","frozen":"fc12aa5c610192395cdedbc364d8cda94f6427a1","projection":"901e669be19f11fae4cf697639ca95f5a80cb7d5","current_denominator":2734,"prior_denominator":1872,"byte_deltas":[-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-3,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-4,-5,-5,-5,-5,-5,-5,-5,-5,-5,-6,-6,-6,-6,-6,-7]};
const files=[
  "0001650164-59a841a9a79351a424f0a9ddbcd5c644f44101fd3bd4dd707ffc6096998a1cb0.json",
  "0001653477-91e72f0e0e607020f346c6d30a68b2d176e83714611a461d42dc83e8946400e7.json",
  "0001653653-da02e90aee273ecdccca8f070ac651db7533cf08fbd96ac28c7119cd5ea68a25.json",
  "0001669162-7185c98b75364242e9c20e54bae6a15b7e379adfec6af5ab39f8f2f062a3b7f1.json",
  "0001673358-5225c90ab5837f6a7a8815bd1707c5900583cea8bcda1f9319839b92abf8ddb3.json",
  "0001674168-c3df34e661aa273d35e13af68b6dbcf5cc8d5a9288b7577e6ee1cd992ce3f342.json",
  "0001682852-cd174fbbb647bfc8b1bc42c6d9c4e2be4c3c1e626201fb2b2b5b5cb92cc84e1f.json",
  "0001688568-197bb6d3c56e228ff38526f63d7961631fa4adbc5ac4c8897de742b07cae28d4.json",
  "0001702744-8ca8f633681e8c9480401c25c82ab532df821fdf8bc496774293982b5fd179e1.json",
  "0001710155-3b88308655a1ec8ec04fcb89c303afc1a318d87ec43465cd4b1566dc59ff10fe.json",
  "0001711269-122b2dae6821e842f2ee99f84b82226b52ac10f89fffe4f20c56c51870a78675.json",
  "0001733998-5249be0ca71826111de0a2df80fbd9388133e390016483f866caba23cf3eed0d.json",
  "0001744489-050d221f0431fa62d03f0860f312c6d341a68231b6e3dbc407d882df24642444.json",
  "0001758488-1ae245aa354a936675ebc64268bba03b48a756d5bc82fdc1cd3f66b3da8959b0.json",
  "0001761312-69e5f1ea0a8dfa3a219ab8422752c8d1508fadcad83cb772a886f5eebee84423.json",
  "0001767042-b589b3ecad174fad2a0a1537b5152fccec00917c4a44c4a7dda582116226c646.json",
  "0001771515-339b464b5bc3e90aaf598303c0e7ab447ae38bb37652dee5fcf9d5b0dd2a38bc.json",
  "0001783879-e7197adf8f532747f72532f666d6f66720835bff7ea769b3e7bdd501baee8440.json",
  "0001792789-c89c2e0b8450c89d729fe0a198e6b273c3a6c2f064e6b02bfac9f770632e80c5.json",
  "0001809587-2912b3cf62b46fd0fd3d7ae7282ce0ad834145b5e20fab7bb97ea21eec2a045d.json",
  "0001841408-7290932f819f684a31165f2a222032eb56da08630e6a7765f9eaaf8bd29e0d7b.json",
  "0001841666-240c5f42a243ca9e3af66f4073643c11ef9d306a35068ea1cb6fa8e8bc442475.json",
  "0001856525-6a658f46b4e7a17324f3cfe279c5e56211d21579d5b14a5d676a0e6ff605ac60.json",
  "0001866581-0d9743f89953da0bebdc5efe2f5ac9a72c40df97f8785a98da151839c0157c7e.json",
  "0001877322-28efa193955888947f1b7953b79a797e29446fcc2d4767ab58832ecd52470d8d.json",
  "0001060955-7dbc58c85ea9ae711a48596088ee4909454a98067ca98fa2ea80a6f4f03bf885.json",
  "0001061983-e4df5de4f91e0d69351cc8640e56f827b74eb9915c19036a8a81cc35a553053e.json",
  "0001069202-f99aaff354dfb79c8d27e8faccf1c29375dab9f77e00039389b2dcf825bf0153.json",
  "0001084961-f552a8108fa16276464af583a4c6adbf59df06d22ab59f4adde569f8a69401d9.json",
  "0001091667-a110cb47692ce333119cff92f95aa09a87b33ae2958dd7cbba6794bc133339ba.json",
  "0001166691-19eb2bf11b1b2c3c7a53c7e58056d634939ee55874b1976de8313e6d667c0a0b.json",
  "0001177609-965b7c6af68dea1b54c6b105bdb5137f908f712e00e7bb1ce588e274e6cd4e46.json",
  "0001314727-07c9ff87ceb7f3fca17febb2e7225b30b101f504de79dbb9ad482b6d851a9e29.json",
  "0001324948-715301207e3bedfc51958d30ba842c7ae32d9ac1f680947d6653bd68ebd51ac5.json",
  "0001329099-24a70c761e47d32e174ed7fa33629e037215b7ef8abfada60e741341ff05cdba.json",
  "0001331875-1a3ce5c86a970bc2bc8ce1530ac411bc4f13783154634545c162d5b041bbfcc0.json",
  "0001365135-91ceecaab89bd35829bed2fa5ee9793de3f4beca375a58bc33ce3aefb375c73a.json",
  "0001381197-d91aecf0b3cf4fb55014c9a993513c7ce1d8ea64ae041d54e069ec74e3408c7d.json",
  "0001390777-8cf90554a9309980cbebb4fb7e2610caebe5410735045ee07a230858ddccf755.json",
  "0001398659-e894c943b97f4e10c18668a0f85db0eee7ab4b91f6d426b5b01d11a949c31465.json",
  "0001466258-2cff2ebcfb38e5ecff29477a479da39caff77f157ce3452d55ac86f322c3ce6a.json",
  "0001467858-97584bacdcc66eabaa9938ebb977fdf676aa94fc4811363e90f8a567ebe45815.json",
  "0001468174-5fd56c6b74bd6dd444c9f748ca249f6dfc84f6379066c314ff86ad870d9cb054.json",
  "0001476150-97f5b0a0bac5ff114e33f37bbcab31c915f933f3349f55d29b3c5e9f5a65a2e1.json",
  "0001490978-6026e2b09500f8ee07ae5fcf4e73e6ee0f7347d92944fa294c64e3a1118aacf4.json",
  "0001492298-c9f1b4b9dd167eb86e0ad3da071d741c60ab7fec40fb7237a24b8b49c5c9dfb0.json",
  "0001506307-28ef2e241c186f1079e3a8f323a7144fd0ff279692a5d016b8b7307980675dd1.json",
  "0001510295-2ec6c2067ee07e3c20f67f8f6cb5ea6b41251b8af7281c41842ae759c0f4ebf4.json",
  "0001552000-f347fef8c9ce5ffb244b71ed317906a265501f71ba872a575fb5dc1177edbf76.json",
  "0001573516-92435836a59e541a33cc2cf795b9ec7309336bcaa918d5be27cd8fc307a2c26d.json",
  "0001597033-f0b003264175e87a29d7aaf937517280318ab944041076eaa0d9f62479b7ae7d.json",
  "0001666175-284f08e86b280a6cfacd3750f0ce79099a50c0589f04b9d05d86d48e82390208.json",
  "0001670592-301799cf5457f3a260d3bf94de18063b93c95cc37213d1dd8378c14fd4e59ca9.json",
  "0001681459-dcc84a3549c97334e7d03055b35da06d8c08271b735934f7e0b61835a1eb5ce4.json",
  "0001687229-76dbd2e6a49230fe52baf9908168b6b20e4d07fad88ca4f352d9278b34d2b92b.json",
  "0001692819-a0c8ac67627786c7743c16a96261a7cab53578bf9496cb99b7bab0de9eb0d89d.json",
  "0001707925-7bfdc9073583b0d4b8d1ab56ff3ede90a8ce3faca421495c6cc4495e1d82e6bc.json",
  "0001722482-6a79ab34171a7ba78bf304fd1a8de8917ab8c3752aa01fdc502f568e1271085c.json",
  "0001755672-1ceaa8fd84e36033f119dc6a707d1a43dc7a4d271cbcc9b136b8af2aa58a7336.json",
  "0001760965-19dd23b740e67f79fce2e2a159567144816d5d4e6d178a7a2ee74c7c672cb2e5.json",
  "0001792044-b9a845f1a584274a25b4141904f87b628a95b24ce9cf8fce31f25e0a34b05ba9.json",
  "0001827090-86f58cf50fad9307ad0ef52487f0bc4bffec4c618b20cb4196761e2e74a7b35b.json",
  "0001845257-f56b72da7a4220384adc32431f0457f40ab9a6cd474f36325b3c5841509d46e4.json",
  "0001094831-95f867c79e966e3c0be94830bb6717893cc668e2763210c44d3ef549b3cc7abe.json",
  "0001141391-d7259cf4efd7ad896e0e17b0f887019d16658a408ccb481f76c57afdfc135a68.json",
  "0001160330-c3ec71c981a89c72afc574e1c1f530dae63e60b8d7eb1df2bee45826e21b8771.json",
  "0001179929-da24c9cb9199739393253f6f2e8e621774c1a5d58867745ca7d5040b88120e6b.json",
  "0001269238-c3f638e0efe7281081eec90ac4bd373996d72282ab679f45d44718c8c07771b4.json",
  "0001423902-b899be30f03e4a62ecd685cb3b2bd09d6c0c81857e838e9d18e2f159f1695e35.json",
  "0001590895-b2f42c5669cb4fd518951332d44b990ecee4b0cd27539a84044a411e330284e7.json",
  "0001637459-d9ce34c3f0d2c87d0ef6eec3cd12d0b1db237e5ca3c1aa775341335ef2b38fff.json",
  "0001748824-c2fe11bbc4808dfdaf59cfdf8f552ad1c5a9b518548579d5ae85db276ebcd659.json",
  "0000002809-c5a84310d046a4b71c0a8183497b5ba362da7a6a160bf3245001f22f3826192e.json",
  "0001389170-57ffe0bb9dc48b3dbc4860329c7e7bbcb47fbbd725b6b157d524240ce20109e0.json",
  "0001520006-48e61d437e5875be7596ddd927b46610511e64d445cdc1cc9a620b5bc5699165.json",
  "0001618673-8ce1c0a0c0c4e08938e3d56d60f96610026ce1cae37a1a700233d8e252d7cfe3.json",
  "0001718512-40965292187c442cea1dcf6fe06c956063830e3612cf39388ba1b357cf239a4c.json",
  "0001650132-7cf7a1c369e6fa38ef57950de2dbc81f73a29c3ec67034b99fae24f8ff6dba95.json"
];
const facts=[
  ["0001650164","debc824b017f28fb74952a62313959ec60e58db5","02eac1f4d612643f3adf5a378523bcca18953cd0fb2f011b618ecb81885e4e3b","069c341c86ccae1034d15f05cdbb923ed62a299c544f343567242106707e13c2",785,"f8c90f485e4a7cba7ee3a0f63d9b6ba6d126b4b7"],
  ["0001653477","f2a852014f1a08ea5204123de2e220c092f95320","e887fa5cde4a86d7c0ae157c4de8478eb8fe798fe1a0ca54211bdff16480c09f","ed916fe91b4467df1aa70ba2bd3808dedf98d1cad1f132ce78e8cb252dde66eb",786,"0b28623ab043ac2130aaebc2d3348d1890611ecf"],
  ["0001653653","378705fc1228561eff218108a4617e6b59a75f83","f1870d07c64bd4ef8415f3387db278272b1ce4c5ee294a795944b9d29163e040","09834ba49733ff51a8080ea87fc5f3bbb100cae85c372c48b43820220391d9d9",787,"6b36ca4ee6e19a1548c5e30b0315b5ba0ee60191"],
  ["0001669162","908c3a07a400b445cceb141849e4ad743e5288f8","8ecf82d56a7600940bfba2c965c429e59a66e3508564bec765b89b5ee33e278a","b87f70b0d18b2023f47c9ea6567c9ebfd0a2ffd66a46e7753d1412de34e5c13e",788,"3f5838f6b6575429564f9f5cbbcfa2c0220191c6"],
  ["0001673358","b405267cddae07b2f256d7a64b60ccf817cbb8b6","ed8b74d9a50de3e8e4596c2478afe404e15db2f9b6fab36c0d925918ce513010","b8c37d64d5e10522672d515edff6155127cf27d590a333078e1e11cb5e987051",789,"56a05ac1fe96c1b2bab75254e88209af7c83bf5a"],
  ["0001674168","2df84f72eb912a8f7db73b14dd04c40f4389eaff","18090737489c1fb0add3ab1e6c6fb8aa41b0b6eef250fdf1402dd603a0e0d4e5","89925cf591d16b91d4a23b22b4a9baf61a4159eace8de3d4789b91c861c690a4",790,"b90ea7ea3c05bf2a8074212ae1e38e626c7b98af"],
  ["0001682852","ad02946c8f129566c03cb1816df86539bb7d4777","049aaa102801906d26a6d0a47e0f5e9dca93432a8647ffbffa89f22341405157","64c952ae668bd771b8c377f1b9bb7641e5a60ebb137792bc43b46b94d2a87b46",791,"4b7368c7f71690bcbfa683db108d5a9f1f6392ea"],
  ["0001688568","91f17a95780341ab1e237e4535735a438bad8d09","272c6ab586c4d0f3ef114da6d4fff3a6e506ca03980e58972a13defa2b7583cb","36fc0aeacc607d019251f7196c832a0fd64431437e04533b8642e37f1b1ca485",792,"52dcd2711018debc3ce0d7078ab7f63039e64f4d"],
  ["0001702744","75ec13f048f9cd40e0d6f426f7eb44fdaa0df1ce","ab60ac0d98e4e64470c5814c1a715b8bb08c1899a940501e66ad5ee19dde815c","3456c0ca759e5b9f2ea86d403ece1c66fd196d5f643a67bbf483af2c0bb23e5a",793,"721c041e1e280e63586e48062c46edf4bd4c6b62"],
  ["0001710155","8224ab788a45d125549e236b9886f9f0293d2e51","8e6b5846a22cde686db4052b222d035e7253e04bd64fef1a965c5e7b555fe8bd","48c52cfc20cb96dabc5df924a095129f70b8d7ee280e3239d0750e633df6bc87",794,"d1b30b5ce1518bf4797a3af789679df86aad0928"],
  ["0001711269","e61f2a3ff3c8b414b2ee3a131b90f2cf14876100","3652aca504a7fd833b869704dff3e54b879b23247cc349db56638eb4e359d157","7e781ffec728dcfa890cda7fdf097c0e7dfa68b57b78367759f59edae73fa7c4",795,"5bba966b32c024a95b9cdd00b6d05016a55be736"],
  ["0001733998","d1337aa8351d932bb8240a036790c8ce5b5bdf37","6b7a4c0f0dc8cf3fd612a28c29fbfd46adc70263be6866037d50b2d8cd0dc785","52497665d8d0db4ed2641e7bf4b429ed9a93573d9431bd35138058f04a4ba448",796,"5a54380d915231c26ce0698712f72dbbe75d4b07"],
  ["0001744489","af158ce838a1ad48ccf6e9cb4453361a3210f37a","98a1fb48d876e88ae4636bfbe502f1825cd7a89bd39779ec1723a97130b30cfa","29243f87c128fdf66797c297bc43850d59453383e471dedd57354ab298d944b1",797,"57288dcf3e452507a58ca6969fe90305931766d6"],
  ["0001758488","7c765dd599069298ad49682f351f2226a09c40fd","28c346b3bd51e1e96af8702e74c971bf13091fe6084749507612ef7945f17f6c","54daff30fe3d9554f78eb97a97a3c3f8e1fbf5f6751bfcbb5da1c62d62119746",798,"3a060f94c2fdf8d24981e4022fff9cb03b903532"],
  ["0001761312","9b3df95e93c4a95f75a0bc8ac6661cd61e00e2c3","ef83bc75eb5208f3f2940da14dfbadf79520cc5b0cd35c8a5019e932a29c46f8","e5ce2de1dcc44e2f9524fc4ee14e434f98ee2365e688e60dacebcd46176677a9",799,"18007ade107b7e60f7cbcba0d0531019f884ec36"],
  ["0001767042","633619db6c653036a5ab05f7d29708d1a2535cd3","f93267f06bab4c702c5b6f8217639200c9b2c3d015c4d29de03c1043ea5010e7","d21fee8c0721346ecdae65c436e9a1ee88860ec180b71a958cc5695659316515",800,"d1c4ef1205fdbcafeed9e54f472020bcb06ee0da"],
  ["0001771515","59806b94b1243cb1c1e9cecb85c3acae2c389764","2a109394fc1fb128efd7c930c454de8bb41aaff4ae781530c61ff8079125fdcf","cddae73c8c09033c9cce329d4f9a09710c538a4422b6be65c86e1c1492095089",801,"d0bc590977585d43a60ae5956f0e0723d3137748"],
  ["0001783879","d1fcf3369ede52086e3a40820331e8838158de34","fd225a40737b6cef3e7f8d5e98fda2e281fb3011b194cb61f801288eff72b76c","5c2464110dd87d5e787321a8bfd191953fb9d1db8a0859935b85d2978c81cd8b",802,"cf561b42cefb0855c257e33784828ef014cabc36"],
  ["0001792789","0384eb2f1f6ee1141450cc04a779ece3fc8d95dd","047ed06a0ed3badeefad17afd3d0d7fa41caa0097a07024c50de6a5f6e86eba7","269d32528cbc166dfc9104056dd14151f1d9d3b0d8006ea2182f2c424b63925d",803,"7955a734d319bde9c113f845c40393fdce7cf4eb"],
  ["0001809587","31ac94fd48c503e1b807b1d458dfc2a456ac93d0","f58c2523a1afb7800fed53bfc6e3274becea3f6c3034e51ca5d67611f87bf260","433184afcc2062947486ac6eebfbb5fc2e7f763f9d80156e1b80160cd03af417",804,"44dcb03033aeece907c7a78a6fabda1022d24ba6"],
  ["0001841408","0f8e4ec5424cc7b0d1c8b7604033e0d260336d42","7421e521df623390b03af6809a1d1c08c315e5fe7982173baac5e56a4693286a","00018261220f0b0de1627827da63eae9c3f93a8e5a68ae2c3aae8bb2c8ffd5f6",805,"bcb26134c4ce7f1684f82d9bb98aaed6b37da226"],
  ["0001841666","12f57481424a4cb1d3a7094681bb443d6bcf88c8","34e48584e08afaa73c82e283db491a5af16077aab7c815d78cbf77216fafac92","62839f35cbdf94e667d1b470c5a22463105d57aa834037a96c174e07660595b2",806,"bf30aa8d471970a5ca50b36b4d1cd20e384c4603"],
  ["0001856525","73ab4f829ea0f34fc5afaf4f9b39d2f63c488022","cda8a4ec577300fbc4011d56c1fe7b10820dfcdf4634fe422f70efd506224b5b","2c65f53f72435e3a1bbe38825db33497667588d834b6603c6124a03a8d105944",807,"7c821f96fc1ef9ad7d596de3fc8fb12b5333f20c"],
  ["0001866581","fd2ce41bd4ac2989c4b06f0a1d2a1834277bdebb","64dd6b1f653571b8249015ac8ddd2d84cec5a2f5eff8436bbba147ad592883b6","d1b2107f2c32febabf4b3d7b7453a74c3556791e6a5416c7b0b6ddd6010c42b3",808,"09800086681d22689c7c4821bf2b20a26a09974f"],
  ["0001877322","2d5e977f01f53d12c044107a3486f235e5fcb8a7","a6ba569c4ef562fbce746bbe5d00699371d7754228fbedd885d29c5c418f1e0a","b6555f3e465a08024206469bd50b85b15c36071936e7eca6adeb9e8b237c96a9",809,"4c1fdedf7f190d294dbe8e34f0fe3e2ccecbbbd3"],
  ["0001060955","ecf006012fc51db31df0b4dfcf4d2ae47e7bb671","a4f78a56a2584e4edaf18989b688b6eeb24e9f1b84c8a7aaf3120d2a23e1e1b2","8c6d067b4e2be1c743be4a6bb48111d751854678a83f740c885c24c4a15a3a6a",810,"69aa05fe5747eee4b5e3061e84070ef6ff241c59"],
  ["0001061983","321c7abfe6eb62f73a64fb3e17165935de2878dc","3c7550831ffe0ff7b316aeabd7d9444fd3f593cab9ea147c01d9e0c54ec8da0a","d93b27a679c4938c2004a4fefdd0c022e161246461f9d23364ffbf38d7cb8faf",811,"b962e234f429ad228bbfc8af9033a5459931ba52"],
  ["0001069202","f132e8bc05d2a1a9b5074a0a0eafddbc4eeb11d8","0a8e114d95d399553a844c9bca441a56a0b0305966d0fe16f0b818edf6e35c71","6c5c90010ef6af25e8c3f95f3784c763aee83fb89e55a96ec52b19a72a4c5d13",812,"4328c1d11d34244009d7902bf67caf76c96ccbc8"],
  ["0001084961","b09fd97ae8b81711d4bff9be434a96db1942434c","475c14faba6ec716d8a0807a0328bb03ddbac29ddc14088510989b6f700a6b67","30f435520dc7d92fdaee4f21001b8bfaaff421ef7bc90f6ed8ca6e8d94b47894",813,"47263e23e429138bd88f889318e55e0d8adcca5b"],
  ["0001091667","4b6feed0171dcd5285fb763426e7041ad6099062","086709dd78c09498b88c3de3c3ffcdeba0adc0f0b08e7470039ac600d6149b1e","a33934aab45704ce05760f8c0d4eb1c25e70ceb9fead740b2e8caf34ba8bda51",814,"e0598c4cace1ca14232d42c391bc5cb64ff4f87f"],
  ["0001166691","4fe90f97fe9d00143f69dfc943ee816d6ba0fe78","ec389759d24defd7798cb6984ddb989d9960dd4813de9050476112fb815cbcea","e710b1cb801678ce67d96780a671e500605ed0d3131395174f9026d4e53987fc",815,"9d5857729001b5584dead70c0f6e5ec8eb6c046d"],
  ["0001177609","fa25e8eaa5e518d910e72810a90b3dd0e45d9180","ba8cb037a9b8b7cee5fa18291a8087d50b30584546c4cc238ed789cf445e1ef2","13467c00751f3e2eaf67759d533c84c076ede580a29da2758a3168ac6e6bb14c",816,"cb357f01f74e8e55668d43c9352b70d2566198aa"],
  ["0001314727","e3cb4a6e4bdff98bae49b76bfc1f6e8dcaf3e5c6","731891ca2bfe1df30a1f261dfce24b79e3c6ecc97f12f4574748a8e179e713fc","1b2ef540c451c41e2f8ebdef6f35803a790ded6b55559c0e4407c14f1cdbb6bb",817,"c4dc6cde017897e4e0b9933609f5cf9dab3dfd23"],
  ["0001324948","3a1bf6eecf5c268498111ca6de032005f0888137","580daf94e67d7943a0b0adddea614884c877089f3efcad004b4b7c5f696cd8af","45f66a4f78db35e32ec88ead21b06860fbf2dc88f2a2baaa73da5bd0ee55a5a5",818,"825789ff2c9b07b8e14b424c778f1b9059d92381"],
  ["0001329099","a7ef087e9ec1b9d42cc432672fe85c9056a65876","1274c2105cdbc74fe6eedd5ca45d422ad903c59940919cfa7370cd220f764db8","c55c5f09db7380d94c19fa4bd3240ac77e7c14bbb5f27c6287cd0a5611414bce",819,"d93bd9361466404f12e76fddd5205346b26d1c63"],
  ["0001331875","e91b2efbee02556206e22e5bdf60e740b130dd6a","634011f408d4f09a0ee6adbe61051d619435e0d66c9ef7e87fc0fd7c2b3548b5","40f4ec299017957b4b01d9a5e79af32cd3267e0d46ff8451d192529705a1293d",820,"671045dbb5e52ea66b1e39b6b29da1936b99acc5"],
  ["0001365135","01efea080bf8aa3122828ac6a23c11e4dbc4faf7","47665c73eecc2192c9aa6b72195fcd5690ed7f01a244491b87350db96a5a611e","0173eb0b081883703f3201de1cac388bbf5fb79b180acddde0ca123386917043",821,"21cff6eb4cde22aa4cc50e0dc6f50734775eaae1"],
  ["0001381197","2be60ba176a104af2f67fb00c08cf968ddaeced0","77c82e50e3dab4cead0bb16962db0b4cefc112a5e1178c6dacea51e3eb87f168","1cda1b4b753fddb53d415fdb48abce5c875c0967ae7bb29cd9bcb1e9505b47a8",822,"3720827b366431f0ddbe004084dccf715991b45c"],
  ["0001390777","24a645cc0eb73c7d57867967dee7a0f52009582e","1b85a2142a36a50132f7a64eff68187657ca461bca61578aaec543d88bbd38b8","5b0b9f65c6d7b77794854e5a46ec915afefb604843e8f63e953697719678b8dd",823,"aee01b4c9df4cae67a16209fd58ad2dad476d5dc"],
  ["0001398659","67bc6fab94b5fc725943faf0139ae613805dee95","e57e2afb471de94ee2ab99dca7612c5c93e6b25b0564af18e6ee994d3b34ddd2","7a91513a1e2f962b90b267868ca3a6ee54ad119afe6afd2766c2db3efb564779",824,"1746dd62bfee6eb0f748f40f4fb9934a8f8d5d66"],
  ["0001466258","71e4b794b9d2f26983ad8d9bc3ab82cd68c01574","9c4b1b8442210d61c58dc1609c2c2d7dafa497e365f36d33d27ce0fa8b219831","6eb8cd7d99292bdbde0bcf74a2a2046ca9f71c5249fd3f2985e2820dd22b49df",825,"92280a9922149b3ad0649133bdf1675537be0862"],
  ["0001467858","6a1d9783518471e05d01f4e8ee40814864b4791b","3439bbdeb7310d3d1823191347e50cffaed2f1b1727b74b167c4b3e7c1e7b072","acf976bdbf36837a5702bb617475dbc33cb1ac8d932862cf908db58eedb96844",826,"cde3890a79041f85b9a2e488ad3edeebac9b2ac9"],
  ["0001468174","433e3ded08ae0a4fe2c9ac820de437a0b339ff54","afdfb7b7cc0802ab3d3ae43cf9a11cb4f91e7fb61275055bc95f6b0aea2bfba4","9aaed8e64368182160e3dc9cd81f87d13848cb29e605a363151c50f5dc458587",827,"15da450dc21c546dbe522ff35c4e331b2461a1a5"],
  ["0001476150","959b0a54f01f3aba870df5e58f2a5ab79fa8501e","c4da3c039ea6dc2c6473cff32e9161aba55c71dfd9d64abbfbd5d1b9913f26cb","80e5d96a3099ae67ab9580b04a5dcd30501a6ebee81b89d4ef98ab9caab2520a",828,"e439b9511d844e20cbcefcff17dff1efc5f6abfd"],
  ["0001490978","bbff3669b4ab6025a9faf54d59f16621b92b3756","9d9b73433b36036f6f2a41842b98d7da506d2f0ad2163f66137eccd62c12adae","002ef997fc4d97b4f22380bb3f83db493003f5bb3a81b4a26d949aeefce861a7",829,"fbd19dcf75085060e7558b53d6011d2635067b52"],
  ["0001492298","4635a1786d8136bde8cf4a214fd8b83a6a277bdd","4173f556b7827f62fee2c45b736774fa6c13e16f09846a27f632343da6380c93","e081652124f010af7105bdd119107ea8962b1adb633701bbf034497339bb5222",830,"d58136003c9e5ef884f7617d9e07c160aa0b9856"],
  ["0001506307","da3984c73af7a75dcb433a03de54bef6b1602ff7","975141768bada0bf3354e1e078e036c6673194b92ac76e89da3f6596e5140b64","821558d3ea78cddab97019042bd0e4fc9fcd916390f19eb39c3efdc8601bdcb4",831,"e4457eb54243e214f154bf19d68cb35113d3590e"],
  ["0001510295","5872441a1d6498c3b928774393c9784122ad848e","bfd61606e9264a0dc8de23714d6578c384c308b3971f926baa5d438d37da3181","acb9fffe9a84fe043595ebb878d7862980f35632fc342b32762c2888b8a2dca4",832,"5298c9becfd4f0f687db3c2fb1e7ed85940a625c"],
  ["0001552000","6a6442d7c7c3599ee0d5dd198ddf8c441465f52c","064f1b7b7ef1562c947ca4492408734472dc822e8bd28bbb0689285c9d3295c4","c4a49f64cf0ef8abbc7861d37eee1a1f6b5565407842106d88a96c30585cb788",833,"c441d0fe3581a1e6adc3cf8d45e8ad9cbae84242"],
  ["0001573516","587a2cd7d7fc3ba02cac186c64433e52c0f2f2fd","f88aac7c59d8054eae1f26794ef05f89f07e75b34e4b2da804e4406344fd8d5f","c02a0f21be46b44507b8e3971208af918a6228107c8e12953e421b1d89e05462",834,"7cd9f0a567edace94e662fd6abca123d55250cbf"],
  ["0001597033","3359f7aaf7ec5ae25d4ca696db0c1eca68be0a84","c238da565d19d55370dc380da38cfed4a8df1a17a02bcac90ccc123eacddf505","0bff185876a746f24c7cce9ae61a6e47b6302920d67bf28e3dd56679dc7b8df7",835,"d7831f01e801c672d4d286716d68e92e1849bc7c"],
  ["0001666175","4893fae9df6fc609dcc53e19dd7c2a9aa9b82831","81ae96b8b04bd7d520dc1f022f1214ed1543456d534a1480f41c65340ce6e25e","bed09f9d6724ad5b7a3659851bfb272d2710578911f6423cb9e173f6897975c5",836,"483ee4bed71aca1871c6d9f78e78a052da6ec84b"],
  ["0001670592","f3da792bc2b993de2aeb8090c2d01d9c643388e6","dfba9e90517b44b330302bd037399b3aaa846220acd80eb2ad1827c7c2d11877","1f25effef2cbfa03fd4a9499a5444cdfa1f6495b1054ab7eca4c7a580716553c",837,"63763ed3f029d8120328909212b79a95cbee3eb6"],
  ["0001681459","2e078377629f1e42ff81ba3cd94f93ad970d88d4","e0ecddca8b5f6bf1af716f483861017f1f739eca6ee56b8889fe6a73373b1c65","eaead235d1df747d0ac64fb61975edc1c140f5ac77a2b872dd437741c36841e3",838,"6d1f6bfc43661bae6f26262684a3c904d41493a2"],
  ["0001687229","8743172dc850d05d28e68c1784ce9f531932a870","73f9d6c8318aae6a9b25e2eb05c26999d2d56a8b37ba888dc7afd700b7dadb04","e413c04fd1d55fcb36074697c0787332ab234870b24c3ff550f94887bcc33efb",839,"d5fd925fb36f469d6cc17efc2c51bf54f6878516"],
  ["0001692819","547c39891a0e039e885230fbad2d9c146d03db2e","ce792da8cf0ae97691d399424cad86b880a42b23f377b373ce88fb6ddbe8b314","1a414bbe4c3ebd506f7a141dadb4b112e4a10110e8a997fe865e55fe23e61d05",840,"b7b22bf20049670aedb0e2a6baddab91f4c90a5a"],
  ["0001707925","3d8492b39f155dc3fa9e70f0c68a38cc54c8c9cd","0e5935f13fa110a83be535532d42a891066684f63c8c2ab45685c22ae60ab77b","9a87818e31894c71bd07a2222e03999a12658f1d6ce7d5f1985b908489ff6ced",841,"5840eacd04b964d6c4301646490488b1878ab38d"],
  ["0001722482","bee2832da5bcfdd2970912cb244407397888c741","945ef33ae52faffe3d145fbb084e14613373a6365e27d94180dde1bf9f41315c","3ccfcf33be58d3d9b7eac9a27eec47702c18f24d3c9c900b67758c475d399400",842,"d0df398a6c670e69d39d7551e087b1ceab9c9a27"],
  ["0001755672","af300e09658744c5da7edc8a745695e1027a3865","d10e590fa5a099375e1e5599ced22af954734c76254cd10aaee0ac6be5311d8e","44a896e227699a2d1f6d272bf00635ca090837f52c6a7b79e117c790cf8cdded",843,"33ad1f3d88df16e7cfccde67b6dcf9ce54c7e4f9"],
  ["0001760965","f896da9cc769372e106e715986600c13873a0084","0e96b692ac0a31314e8f8d3f369476bfbf448a207b5599278ff97a452afd0206","3b7b4e7df2984a375992ed34610f124b6a31509e78da01f34ec6d18b172724bd",844,"11a94b3b3ac409ce1f6da81b83f36208917f89eb"],
  ["0001792044","3a9821b4b57d7d9338b22fb39847d0eede3d648f","1e8a2d5939fae972c4cb5c1bf4cc108c540f7d2ec5eb040212136bdb081f34bf","2fa6f76756e660dcb08b04cc36d6dff6dd54f058157f7ccff0575c97fa61525b",845,"00e4cd8ef27bb110b0f317818394281cba277d04"],
  ["0001827090","085fd211d3967f011b46464fa881cb0bb0221878","7d0cbe6ad686954e3e8fbab59526c2e096075feb929cfdd6eff38ee002a5c4fd","507cec057a4b9acd64a8cd329baf6c5e4deb7c2effee50a4964399341a3df600",846,"4b29c71d06253c98094eb960881f51c19afff839"],
  ["0001845257","24aac71013831ad0720d55601b95f5e9b625ec60","5386935596ef037059904507c00e41a1df81f00b61f6c647c2f2495fb7b752d8","90066aef35583282af812464ecf9502f4eaa3cdc87172678c33c068fda2e698e",847,"49440bfad97982edda422ef87c9360991c01c1cb"],
  ["0001094831","3c184e1dc7dfbdee02a3079dbe401cc958cf49d1","cbe9e3462d4208675938b2b3ddf5bd7d5f55afbc43b73973cc6bae55d23ff682","a5e57421a921cc93fb0d69e8fd942250507fe1889cf5848b4102532ad68c92cd",848,"56d7f4c0acddc6b24f3c2d3cc97e7d1e28334d84"],
  ["0001141391","66f77145e5590797d8474071c3a07bd053737a95","d16a3d21468c03dc68d6f251c70930df650d2a5a1c3752902c10a9e5f080d070","4b499ae2ab1ddac9c7bcdb7d811f29154d444499b18563a65c5ea41d5268ac90",849,"f803ca3ae2e2b6b09ac51533779b44db8ace9492"],
  ["0001160330","b0ec6d0afc295c5541e2fa21780b1391b3758be3","61a9b32783927f7989281649ef19fe0f85585650ee6725e3a20b86d3d319749b","d15f7c92759359085489dd1e1dde8458e4b144dccfded54d714377d4ca5b8ad7",850,"1cb753f9b02f50c2c8e539e432d860f5e86c70c6"],
  ["0001179929","c1202ce9ae9443b48aef7b7b9472064fb5969c89","1c519c24a03803bada1f9b24df8ac2d825fc7f416df6c8d2e58881e076b3ef32","abd3cdc5317a62a7588f5b7930f8f3aba36e1e32a21b1c7a8ca512bd14200673",851,"00002324765e2a558dad0373f89583faaaff4c8e"],
  ["0001269238","de3fcbfe7053efd9cd5f23bb1d0baaaaa8ec379f","00e990e5b063d188e7a9f60646fcf461b1534d9a6bb6eda39a80cb48f719b5f8","731aa25925e44348ef0852301fb061b44382406ccdc6d9363873bdeea25e63d8",852,"42c9ae0b61bb3be70ec9282e53f53b1f1a60a57a"],
  ["0001423902","64edc907e2d7c47e6ab25933dbfdc2c5cf33d3cf","236eb71b5aab30f211ad3e2cd015cd6854481529e2f3df14d9c20eb4577c2020","9852c8776c889a0c22d1649f146433c647217df081bb7f8576a9342e828181b5",853,"1d43f3636255ebff9eb3b66d83ac70f2c3d6bdef"],
  ["0001590895","6d1b6fb8d9cbf1de0b683ab96e0812359cc0b2ee","b59a350c743ad82b31ac2b4ab320dec87472cd4e2864bdbec46aa534d3f1ed7c","d30b3f9dc48387ceb7555e111774d8180337ff2dcc2942009533c5062e7f9ce7",854,"d603fa17049dfc7a7fb5eedb6c4192df05911274"],
  ["0001637459","6ef8a66b11b71592023ff57a1658ebe9fbf28e6a","06d4418e06c9179094b0406c9fa7e1ef4f0d9c76dd81d6a8fcb54dc56d10725a","663a4d5f6505132747b759b53fec2a66cbed86d7d2ea85beb500d0129771d893",855,"60baea11d499e4f27a0d4dedbd13a2b08e298225"],
  ["0001748824","b6d7d5851a891c615059aeb0fca5803c1ab22930","8cc6b8309acecf94c950fd47bf0043311d70664d8ae9a6ae4cd7683ddd1e04ef","e6f2aebcaced8e967e2be7aa3906a1c472d18188ba1aeec0ef526447db8beb2a",856,"78676608139fd419ccd1e6ca765ad328a2e926e3"],
  ["0000002809","cc352ad3cb2073fe2bb5c3533c50b47eb0940a09","ba9f1c5f6624e54458314dc65579f2604cde8e40acb6f0fd90ee5c0b8d700cbe","64c8f1e3050f80a985481eb662974ce6634481f0d412c5cf9847b5cba8d7231a",857,"a7f8be9f1599b7234c91e510828d6f083157f3b6"],
  ["0001389170","c6785317e818c3f54bfa1deff644ebe4830d27b1","c018800c79d6ae5719b9b5793d7edadc4949145a93f0c29a3d66c8cadaa63c3a","fb74cd928a590159dc16cf1e7c1b00754aaf88d9fa81f100f72bc9e78584281d",858,"f46f905dd9b8d3134dd430882dddc360377ec989"],
  ["0001520006","dbf2b92705c470e75b90006b2608ee7eac1722b5","ce53d8bf6cffe9e2d0fdd76019936158270b40df081ce55ecc53f4debe1554d1","844e3b7a555d353c6cfef5c83d2e3b90334a5057e92735d434c3cc3fed2c5d16",859,"aa401d0edf412b9ac605a6bad789c5e8b4fec48d"],
  ["0001618673","d03593dfaa427dbcc97c54db30ae65c59452becb","f3e1711ee689e2727149e9f493a78ad3f110af4eb5bc11517270abf51506a54b","94d9010c34da1bb34436c821151330dca396875f3a81106d4e3ebde1f06b692f",860,"64e85229e5b8972ec859cd0711ec3a630587d3cc"],
  ["0001718512","550d244eb977c768adf2d40e139eebab91760beb","dc38b70e3554575562fe88e52cfb4a69d5904f19576ed1017e46894549e52751","b3b8b4582d683c8a8df17fcbc4f8cf9bb5c2b007af9bbcfd3bfe64ec27e3e20c",861,"410ea771b7dfba78108067fd583b6651a1e46d40"],
  ["0001650132","e589c282f86ae7c54352a78852d6a4aecb2a093b","9aed9c0eb1c94b5829f150ae450540a87ca5f53249b506ccd7f08c5e88f9cd1d","c37d8d626e97295dca786990b8847aa1369288506c433de4b0bf099b511c36a5",862,"3e63ca5f0c7e8cd7d03a41eec1ad16460f2bc904"]
];
const digestHolds=["0000002809","0001389170"];
const ok=(x,why)=>{if(!x) throw Error(why);};
function date(s) {
  if(typeof s!=="string" || !/^\d{4}-\d\d-\d\d$/.test(s)) return false;
  const t=Date.parse(s);
  return Number.isFinite(t) && new Date(t).toISOString().slice(0,10)===s;
}


const directoryPin={blob:"2c652a3b5df8ce7f042d78b854cd3ad1f004e081",sha256:"0033713e7ea05deac80c2714142749f5b7d67a71e887a2e1eb5d84c0d4b7c2fa",
  retrieved:"2026-12-30T02:40:09.959241+00:00",associations:7596,issuers:6019};
function directory(io){
  const raw=io.read("CapitalSignal/data/fundamentals/sec_listed_universe.json");
  ok(io.sha(raw)===directoryPin.sha256,"directory pin");
  const d=JSON.parse(io.text(raw)),ids=new Set(d.securities.map(x=>x.cik));
  ok(d.retrieved_at===directoryPin.retrieved && d.securities.length===directoryPin.associations &&
    ids.size===directoryPin.issuers,"directory denominator");
  return ids;
}
export function calculate(d,cache){
  const b=prior(d,cache);
  for(const row of b.metrics)row.key[6]=row.formula_version=version;
  return b;
}
// Keep rank continuity even when a cache refresh changes the sorting order.
// Reopened issuers supersede the earlier review for this definition only.
// Directory membership is a coverage test, never an as-of data source.
export function select(io,census,issuers,quarantined){
  const byId=new Map(issuers.map(x=>[x.cik,x]));
  const rejected=new Set(quarantined.map(x=>x.cik));
  const selected=[],index=[];
  ok(census.length===facts.length && byId.size===issuers.length && rejected.size===quarantined.length &&
    byId.size+rejected.size===census.length,"review population");
  for(const [i,c] of census.entries()){
    const b=byId.get(c.cik),[id,git,,,rank,old]=facts[i];
    ok(id===c.cik && rank===c.rank && c.changed===(git!==old) && !!b!==rejected.has(id),"review identity");
    if(!b){index.push({cik:id,rank,status:"quarantined",numeric:0});continue;}
    const numeric=b.metrics.filter(r=>r.review_value!==null);
    ok(b.metrics.length===35 && new Set(b.metrics.map(r=>JSON.stringify(r.key))).size===35 &&
      b.metrics.every((r,j)=>r.cik===id && !r.exportable && r.value===null && r.formula_version===version &&
        (r.reason?r.review_value===null && !b.dependencies[j].availability:
        Number.isFinite(r.review_value) && b.dependencies[j].availability?.last_input_filed_on<=vintage)),
      "review slots");
    const ready=numeric.length===35;
    const bytes=JSON.stringify(b)+"\n";
    if(ready)selected.push(bytes);
    index.push({cik:id,rank,status:ready?"full_cash_review":"partial_cash_review",
      numeric:numeric.length,sha256:io.sha(bytes)});
  }
  return {index,full_issuers:selected.length,full_sha256:io.sha(selected.join("")),approved:false};
}
function build(io,selected) {
  const listed=directory(io);
  const issuers=[],quarantined=[],census=[];
  ok(files.length===78 && facts.length===78 && new Set(facts.map(x=>x[0])).size===78,"denominator");
  for(const [i,file] of files.entries()){
    if(selected && !selected.has(facts[i][0]))continue;
    const raw=io.read("CapitalSignal/data/fundamentals/read_projection/"+file);
    ok(io.sha(raw)===file.slice(11,-5),"projection digest");
    const d=JSON.parse(io.text(raw));
    ok(d.issuer.cik===file.slice(0,10) && d.as_of===vintage && d.generation.normalization_version==="3.0"
      && d.generation.source_revision==="a2b617cdfd686b9ca6730324fb89acb01d715962","generation");
    const [cik,current,packed,decoded,rank,old]=facts[i];
    ok(rank===scope.start+i && current!==old && (i===0 || scope.byte_deltas[i-1]>scope.byte_deltas[i] ||
      scope.byte_deltas[i-1]===scope.byte_deltas[i] && facts[i-1][0]<cik),"delta rank");
    const gzip=io.read("CapitalSignal/data/fundamentals/companyfacts/"+cik+".json.gz");
    ok(io.sha(gzip)===packed,"cache digest");
    const json=io.unpack(gzip);
    ok(io.sha(json)===decoded,"cache bytes");
    const cache=JSON.parse(json);
    ok(cache.cik===cik && cik===d.issuer.cik && cache.source_url===d.issuer.companyfacts_url,"source");
    const errors=[];
    const periods=[d.views.annual.statement_history.periods,d.views.quarterly.statement_history.periods];
    const fact_count=Object.values(cache.fields).reduce((n,list)=>n+list.length,0);
    census.push({rank,reopened:rank<scope.start,changed:current!==old,cik,fact_count,listed_as_of_directory:listed.has(cik),period_counts:periods.map(x=>x.length)});

    for(const [metric,series] of Object.entries(cache.fields)) for(const [j,r] of series.entries()){
      if(!date(r.filed) || r.filed<=vintage && (!date(r.end) || r.end>r.filed || (r.start && (!date(r.start)||r.start>r.end))))
        errors.push({metric,ordinal:j+1,accession:r.accn,end:r.end,filed:r.filed});
    }
    if(errors.length){
      quarantined.push({cik,errors,reason:"invalid_period_chronology",admitted:0,exportable:false});
      continue;
    }
    if(periods.some(xs=>!xs.length || xs.length>8 || xs.some((s,i)=>!date(s) || s>vintage || i && s>=xs[i-1]))){
      quarantined.push({cik,periods,reason:"incomplete_or_invalid_period_axis",admitted:0,exportable:false});
      continue;
    }
    // A stale 20-F-only axis can look like a quarterly series of year ends.
    if(periods[1][0]<"2026-01-01" || !d.views.quarterly.statement_history.sources.some(t=>t[2]==="10-Q")){
      quarantined.push({cik,periods,reason:"no_current_us_quarter",admitted:0,exportable:false});
      continue;
    }
    if(!listed.has(cik)){
      quarantined.push({cik,periods,reason:"outside_current_directory",admitted:0,exportable:false});
      continue;
    }
    // A matching normalized extract cannot prove equality of upstream filings.
    if(digestHolds.includes(cik)){
      quarantined.push({cik,reason:"upstream_digest_review",upstream:cache.source_sha256,admitted:0,exportable:false});
      continue;
    }
    const b=calculate(d,cache);
    for(const row of b.metrics) {
      ok(row.value===null && !row.exportable && (row.review_value===null)===!!row.reason,"leak");
      if(!row.reason) for(const id of row.input_ids){
        const s=b.evidence[id],r=cache.fields[s.cache_metric][s.cache_ordinal-1];
        ok(visible(r) && !s.conflict && !s.revenueRivals.length,"unsafe source");
      }
    }
    issuers.push(b);
  }
  if(selected){
    ok(!quarantined.length && issuers.length===selected.size,"partial cohort");
    return issuers;
  }
  return {revision,version,vintage,scope,review:select(io,census,issuers,quarantined),directoryPin,census,files,facts,catalog:{...catalog,
    cagr_path:"Require all fiscal points positive. Hold crossing and zero paths separately even if both endpoints are positive. No interpolation.",
    comparison:"Quarterly YoY needs four successive fiscal steps of 84 to 98 days without gaps, one annual boundary and matched cash and capex windows. The later directory is only a coverage filter.",
    availability:"Latest official filing day of exact selected inputs. No inference of time of day, historical availability of this cache, or consensus.",
    history:"Evaluate only real available periods. CAGR needs n + 1 annual anchors, TTM needs four quarters and TTM YoY eight. Missing windows stay null.",
    source:"Index 9 overrides issuer URL. No non-Companyfacts exact mappings. Frame only from cache.",
    bridge:"Prior FY plus current YTD less corresponding prior YTD or full FY. Require strip equality, period alignment and matched cash/capex accessions.",
    vintage:"10-K/Q or amendment filed no later than the pinned cutoff, valid duration, us-gaap USD and accession. Hold other forms, conflicting revenue definitions or later available inconsistent comparatives."},
    issuers,quarantined,admitted:0,approved:false,exportable:false};
}

export function prepare(io){return build(io,null);}

// One complete period axis per packet. Issuers may recur, metric keys may not.
const plan={
  "annual1": [
    [
      "0001877322",
      809,
      "f4d4d2b67c22f4f7fd844919e38ae3af70eb417bfa15f547b5129cd619c2d859"
    ],
    [
      "0001166691",
      815,
      "4d4a158ee58cc6a4ad4aaac83a0f3669e7a53e0dd0ff959e553b2e6e38c9d21c"
    ],
    [
      "0001398659",
      824,
      "e9bb793914974d9f6de1e661e8e34a1b977c4ddc266b1e233b5c9008957f5d46"
    ],
    [
      "0001707925",
      841,
      "4322ddfcd240e9b95b0b6473b0adf203583762b899960c13cb74ad048ccee9ea"
    ]
  ],
  "annual2": [
    [
      "0001827090",
      846,
      "a5a79ad6387507e5d3cda62da7fb56012b596a409a5af24e04915baa330a954e"
    ]
  ],
  "quarterly1": [
    [
      "0001792789",
      803,
      "b3b29a4038b5bd3cdb740d37d6e9797aec986690a5985cebbae803d4dea849e3"
    ],
    [
      "0001866581",
      808,
      "b71bb57e465409a5332c7b30ea1506388c6aa5c3b0b4b2db5218d76350d87631"
    ],
    [
      "0001877322",
      809,
      "f4d4d2b67c22f4f7fd844919e38ae3af70eb417bfa15f547b5129cd619c2d859"
    ],
    [
      "0001166691",
      815,
      "4d4a158ee58cc6a4ad4aaac83a0f3669e7a53e0dd0ff959e553b2e6e38c9d21c"
    ]
  ],
  "quarterly2": [
    [
      "0001398659",
      824,
      "e9bb793914974d9f6de1e661e8e34a1b977c4ddc266b1e233b5c9008957f5d46"
    ],
    [
      "0001510295",
      832,
      "4edce1b26a7647f7993bdef800028be59c5a8c5fac4bbf87bacc60b399115472"
    ],
    [
      "0001707925",
      841,
      "4322ddfcd240e9b95b0b6473b0adf203583762b899960c13cb74ad048ccee9ea"
    ],
    [
      "0001827090",
      846,
      "a5a79ad6387507e5d3cda62da7fb56012b596a409a5af24e04915baa330a954e"
    ]
  ],
  "quarterly3": [
    [
      "0001590895",
      854,
      "36ebd9fca8f8706d88015b3a3fcb1a56ebdd1ecd6491addb2a9345151e25cb8a"
    ],
    [
      "0001718512",
      861,
      "ea6d8f623fafacbbbd64f6b293a4341bf89e1217bd485e36453f21c06678e2f2"
    ]
  ],
  "ttm1": [
    [
      "0001669162",
      788,
      "b15c63089adb117977fc2befefab02318e2afe313b0f43c063613a9025130514"
    ],
    [
      "0001673358",
      789,
      "348ed23225a5c19b90a7f0e0eb2d2cc956c8acadd792fd3145da08defe2b64d5"
    ],
    [
      "0001674168",
      790,
      "b6211ef5c7b756e074a513fa8391a35c83734723f9796ed9f3133657718d6a0f"
    ],
    [
      "0001688568",
      792,
      "b8f445e5bf6f243a13b4f625e5b9a8eda497494226ece0e9e5906a709708fe11"
    ]
  ],
  "ttm2": [
    [
      "0001702744",
      793,
      "ecc55c9ac47354a098817f80be2c4c5c9e7589504a5161bad293b21ac8a60bf3"
    ],
    [
      "0001761312",
      799,
      "313657edbc2591366e4e4ea21aed0bc82262be0d20fed1a78bda09806e759d71"
    ],
    [
      "0001866581",
      808,
      "b71bb57e465409a5332c7b30ea1506388c6aa5c3b0b4b2db5218d76350d87631"
    ],
    [
      "0001069202",
      812,
      "41b40e7c7a1c025477c633a93ca6ff169a72385f1db8b29d59324f6dca99d40e"
    ]
  ],
  "ttm3": [
    [
      "0001084961",
      813,
      "fb1e89ac60691a69c4150a34ce2ddb80f104f32d6231e417efc5f23d0103b793"
    ],
    [
      "0001091667",
      814,
      "afa6e5f0e0cc435644527975d8c9b5b77b020acb2044c93acda27a32e7480694"
    ],
    [
      "0001166691",
      815,
      "4d4a158ee58cc6a4ad4aaac83a0f3669e7a53e0dd0ff959e553b2e6e38c9d21c"
    ],
    [
      "0001177609",
      816,
      "bbe372335b7f2b943f697318c5b6ddb67d32f4f2e7999009765a12540f972e72"
    ]
  ],
  "ttm4": [
    [
      "0001390777",
      823,
      "993f0d24c1d37f93e09fe06b20d6bc94100c5f2a64de8996d3501c1e3a5e7eb5"
    ],
    [
      "0001398659",
      824,
      "e9bb793914974d9f6de1e661e8e34a1b977c4ddc266b1e233b5c9008957f5d46"
    ],
    [
      "0001467858",
      826,
      "2e862c9a7a9ead4006ae6dda524d8de41dc868686d23ab17e220a764353c1c54"
    ],
    [
      "0001468174",
      827,
      "4a9fe8a5c79d3be30acaf9a2c155f36ec69fdb7f4abfb4cbbd170e644f4d6a6a"
    ]
  ],
  "ttm5": [
    [
      "0001506307",
      831,
      "617b3f8389a290333e68bc8e4d5db1d1287cb0718d5a8b18c9daf439db024243"
    ],
    [
      "0001510295",
      832,
      "4edce1b26a7647f7993bdef800028be59c5a8c5fac4bbf87bacc60b399115472"
    ],
    [
      "0001552000",
      833,
      "69f454b163df2570f7fd25c774fafe6d6e1843894a6f55893d8adb409b47e297"
    ],
    [
      "0001681459",
      838,
      "691957d080a18c420e5c7cdd5b738f944edc3e653acea4133332ab47c747db31"
    ]
  ],
  "ttm6": [
    [
      "0001692819",
      840,
      "db3d6e91c96a6bcb49ae273f51907ec5a6eebaead2deeab90526dae1706680cb"
    ],
    [
      "0001707925",
      841,
      "4322ddfcd240e9b95b0b6473b0adf203583762b899960c13cb74ad048ccee9ea"
    ],
    [
      "0001722482",
      842,
      "0ed8861f40c043ca3bc19cd86a1b480f3569c7e58799a0849b3b3a8e7a60c9a3"
    ],
    [
      "0001792044",
      845,
      "c4f39713c84a737b9e05460d7f90a326fe79719b86c04bae2c0fc04b395eca3c"
    ]
  ],
  "ttm7": [
    [
      "0001845257",
      847,
      "e451fae14616cebeb2d740e8c29d16a65a319f1585f1a789171a86591d1f923d"
    ],
    [
      "0001094831",
      848,
      "890aa8bd45006d8f50e84dbbde416ee29994b3fa6653fe667f86765a4b580e81"
    ],
    [
      "0001141391",
      849,
      "8545f9b7858331d343424831d159aa833d74f2297d6d646a111221331dcf563f"
    ],
    [
      "0001590895",
      854,
      "36ebd9fca8f8706d88015b3a3fcb1a56ebdd1ecd6491addb2a9345151e25cb8a"
    ]
  ],
  "ttm8": [
    [
      "0001637459",
      855,
      "a589873925df324a7d809e3b1dc0213243e7c5b29a7b86bb574c3e418da1543b"
    ],
    [
      "0001618673",
      860,
      "55f9f2a0065586040bc13df09e9cbd585f56e48e5a3eb338837ff1b423e12597"
    ]
  ]
};
const sizes={annual:17,quarterly:12,ttm:6};
const pins={
  "annual1": "d6e356ea61aecc5a2ad161e6c0d0e9170785fabc9b29cb41101559008a99484a",
  "annual2": "e061f32b4567054a262457f2dbdfda713263c38af969ade0333b63927a765d34",
  "quarterly1": "19c5ca405b22b53ea1c7afd88ba1d93d080bc81c8c4b11877c76411df79c7ebe",
  "quarterly2": "857f0b29b8ccda8db435e2da32c8903e0a0cdf28db24ca5692ba56e3b97d3ee9",
  "quarterly3": "19ac0d106eba84bc9de0f1bbfea4b1bdb86a3d603680a1e646052ed3566b3946",
  "ttm1": "96479b89295facf52fe257f646b800f1bcb0c47beeb92f1c25e100c1f6963ec6",
  "ttm2": "94c85434021f358ad896b40bcc1b5a1713b10f8da5c7b9f13f738a45f54db8b5",
  "ttm3": "d1f2e9f6b6d84c154731367a2b165edda72d0a3b6f943496591535ea61c1010b",
  "ttm4": "3d906420bc05a86a8d653d0249b196b4840c04a3be667137dc9c520949143a4e",
  "ttm5": "bc9b29aaf67e6590a15fc7c6b37a9a0f0449b44664aa78408cf01c0db3893e70",
  "ttm6": "eaeebc95cfb60fb2e9867adcaf783e74d6c7582c55382b752962c5494a709fd9",
  "ttm7": "e12b383592df94c854233ec5ea771b89ab445730874671950974e8d83c9e710b",
  "ttm8": "2a1c95719f8ecd580027cd8dc245185999c2d45bc6bf32f429c88296ea70a871"
};
function selection(group){
  ok(typeof group==="string" && Object.hasOwn(plan,group),"group");
  return plan[group];
}

export function packet(io,group,issuers){
  const selected=selection(group),type=group.replace(/\d+$/,"");
  ok(selected.length===issuers.length && selected.length<=4,"count");
  const packets=issuers.map((x,i)=>{
    const [cik,rank,pin]=selected[i],j=rank-scope.start;
    ok(x.cik===cik && facts[j][0]===cik && facts[j][4]===rank &&
      io.sha(JSON.stringify(x)+"\n")===pin,"identity");
    const ids=new Set(),links=new Set(),cells=[],keys=new Set();
    for(const [n,row] of x.metrics.entries()){
      if(row.period_type!==type)continue;
      const dependency=x.dependencies[n];
      ok(row.cik===cik && row.formula_version===version && !row.reason && !row.exportable &&
        row.status==="source_review" && row.value===null && Number.isFinite(row.review_value) &&
        dependency.metric_index===n && dependency.availability?.last_input_filed_on<=vintage,"eligibility");
      keys.add(row.metric+"/"+row.calculation);
      row.input_ids.forEach(id=>ids.add(id));
      for(const k of row.bridge_ids??[]){
        const b=x.bridges[k];
        ok(!b.reason && Number.isFinite(b.amount),"bridge");
        links.add(k);
        b.ids.forEach(id=>ids.add(id));
      }
      cells.push({row,dependency});
    }
    ok(keys.size===sizes[type] && cells.length===keys.size && links.size===(type==="ttm"?4:0),"slots");
    const evidence=Object.fromEntries([...ids].map(id=>{
      const r=x.evidence[id];
      ok(r.cik===cik && r.cache_ordinal>0 && !r.mapping_hold && !r.conflict && !r.rivals.length &&
        !r.revenueRivals.length && r.filed<=vintage,"lineage");
      return [id,r];
    }));
    const windows=Object.fromEntries([...new Set(cells.flatMap(c=>c.row.windows))].map(k=>{
      ok(x.windows[k],"window");return [k,x.windows[k]];
    }));
    const annual_paths=type==="annual"?x.annual_paths:[];
    const comparisons=type==="quarterly"?x.comparisons:[];
    if(type==="annual")ok(annual_paths.length===9 && annual_paths.every(a=>!a.reason &&
      a.points.every(z=>z.usd>0 && z.ids.every(id=>evidence[id]))),"fiscal paths");
    if(type==="quarterly")ok(comparisons.length===4 && comparisons.every(c=>!c.reason &&
      c.steps.length===4),"continuity");
    return {cik,rank,pin,file:files[j],facts:facts[j],cells,evidence,windows,annual_paths,comparisons,
      bridges:Object.fromEntries([...links].map(k=>[k,x.bridges[k]]))};
  });
  return {revision,version,vintage,group,directoryPin,packets,approved:false,exportable:false,admitted:0};
}
export function replay(io,group){
  const issuers=build(io,new Set(selection(group).map(x=>x[0])));
  const data=JSON.stringify(packet(io,group,issuers))+"\n";
  ok(io.sha(data)===pins[group],"packet digest");
  return data;
}





// Full issuer groups overlap period groups. Never count both.
const full=[
  [
    "0001166691",
    815,
    "4d4a158ee58cc6a4ad4aaac83a0f3669e7a53e0dd0ff959e553b2e6e38c9d21c"
  ],
  [
    "0001398659",
    824,
    "e9bb793914974d9f6de1e661e8e34a1b977c4ddc266b1e233b5c9008957f5d46"
  ],
  [
    "0001707925",
    841,
    "4322ddfcd240e9b95b0b6473b0adf203583762b899960c13cb74ad048ccee9ea"
  ]
];
const fullPins=[
  "e4ed2ebf1096f355ec46e2463ae115d426a5ac8d46d51fa69a857a4b9cfb8110"
];
export function complete(io,g){
  ok(typeof g==="string" && /^full1$/.test(g),"full group");
  const i=Number(g.at(-1))-1,expected=full.slice(i*4,i*4+4);
  const issuers=build(io,new Set(expected.map(x=>x[0])));
  const result=issuers.map((x,j)=>{
    const [cik,rank,pin]=expected[j];
    const bytes=JSON.stringify(x)+"\n";
    ok(cik===x.cik && facts[rank-scope.start][0]===cik && io.sha(bytes)===pin,"full identity");
    ok(x.metrics.length===35 && new Set(x.metrics.map(r=>JSON.stringify(r.key))).size===35 &&
      x.metrics.every((r,k)=>r.cik===cik && r.formula_version===version && !r.reason &&
        !r.exportable && r.value===null && r.status==="source_review" && Number.isFinite(r.review_value) &&
        x.dependencies[k].availability?.last_input_filed_on<=vintage),"full eligibility");
    return bytes;
  }).join("");
  ok(io.sha(result)===fullPins[i],"full digest");
  return result;
}




const priorPacked=[
  "c3784ca184343c16e2de5e57797a5563a2b888d280ab340a17c4591c63bde484",
  "0b0b9f6a76bbf907d136089e053f40a61a824f27dc72bf1a79b855327109bfed",
  "911017d2a2b06995dd533649d2a89ce9ae9257368880f918701bb9863634eb86",
  "f45ecae5830809dba0fb618ac6391f9e95eae91c9c0e7e1ec53b92a4de744ae9",
  "3094e312f30d2f3cbd8087423b6be0cece285c1b38cb5d80f99cc59272480181",
  "6ab6eb11637106ea2379e49f94688f5615046450388b877b6c7d2dcd8fcecdfb",
  "87f611811386dd070f9ce6821f4c290c852d2df87c803930c288d4495db3a826",
  "12227e88a858202ec7ba1b144ee8ef0221267c8d1633a884f6e6c3baaa29d239",
  "c32029789f0812740bbe4b00adfefacc4fb2ae8d8d7685a4ac9c982b67f101a8",
  "cc3e184ca0a26f7cccdc4dce5ee75a790dbdf86e68d4528c40bc2fd05fa2e2c6",
  "7d0e8443d924c8c72dd5cedaeb2a8dd7fa2a57f6f94a9efbb3f392abcce8506c",
  "a536d65c4e51056e2a5b6e7106fefb6867bf24ceee3ed5ba307f2358424ff8a8",
  "847365032c0b6c84f9d973b0074536d2086b505cdd531aecc7adc914e9e5d463",
  "14b02aff24dae9123adacf8890bed9404d32c34d3ae28b225d3001802b05f5ff",
  "795dcb04c190fc4069713295db1b257457a911dbeb95aa7655c1e8ee3355dee9",
  "80c7cc2d8e8bd4d5c2834004fac3fd1ba9a5f54e3ec2205eacc12587056525ef",
  "b116fc0b6fa57ee46382ffd023dee16de3f6327762ede289fa9abe2863737b22",
  "73c07e46e80809a4bc40523d2c3cf17c96f97a6442567782ed2df0fd4bee28d3",
  "4497ebb237cf8e1b39f0372eb35b8dd675c091758ce35e181a97289937de40cb",
  "e14d18d84e84b67c36124bf9c9c556b1af5b6eb6c24013e5984569b82ae3c95d",
  "9f279c68f07276bd5cf3950871f1937b1ebbd0f119ab1275b04938c32828fdfe",
  "4a812b419f17e3e6405ef4f2bcbeeadf0df04d3a6efb4728735211b3f3696292",
  "2667ef963dd3a4de7501798285a895f155bfb2885c6b97320b673fdf27a4d756",
  "92ee4ee90f1d147e0db3fc739a6fae69a0c5b4567872be7c4462cade75b02d9c",
  "622d786be86180ea9642137fb604e111bd4ed2dd0f753ced80e89788245c4905",
  "5e26be516f85474e0b609b09f07509773d439e63b87d9ccc088434f3a1e00819",
  "bf0b9142e250ebd1fc44c73592c1bfadf25318dc8b945c0490fd2e55f2b9b12f",
  "78eb9288b9bccf6b7436a8508d663a864d397a342850a1ffe1fb2d395936602f",
  "14acaf1bc858c8374693744e96aec4ca77c01875ac03c5e421488a41c8c2da02",
  "70f014ed58d28614654f37150f6a1e42cc22a38e9883c326a4bec5a1b1da6bab",
  "90936bc55b12153a6af4274a7841c72ba13d5adbafd0535e1f7a702e6884ceaf",
  "718ebbb8ef5da5a00cf8883d11eab47966ad27bd0e5d938c3c23a09bd165cf62",
  "c1ae7d20898090f2b704abe58fbd674018ca6b75b40903ac7865d04f8d70be3f",
  "8a76361ab37543a0be3d096e4feb88422df4a152540c5604cd7404073b312ae2",
  "cb03728617fb5e0bcd87ccd2302202d90ce04c1c4acbc2a46a5f4edaa44eff21",
  "3b94df204af1d0dff14f638c9ae1fd244a9c4e95876859704ddeedfec6f5b3f5",
  "5eeaa581786659646a80b5fbba27a439cc41dc32aac75f0d75a872d65e8e486d",
  "22cbdf0b5eef6e360833540f78664f264fb701006c96055822d950f0bcd6eef9",
  "b5998724d2bdb49f1daa5378f64545d8cc0a282929331a17ef9059baef558d61",
  "b857f527728a34dd7eaaea65c135852ddfeaf3bed257e1b6eb43f3827f4c4769",
  "7af468402ed1f86873b2d49705140de3fef5f3dcb38c557e1e86f102bedeefad",
  "fc3d9bfd0ce6932a6d0eecce044565cdfcbaa755a141bd6e35d47d42b85d45c6",
  "32413dc6950c102bb91f9a45409be3d63b98ad2609642586ab35cd261e3bfa99",
  "74f1609993d9509ae9be983ef64a5e75fd350b427e604bda3fb287ac1eb39d73",
  "d90a13a453e031e7b6f6ae47533fe7bd3818b1bb1934b1ab62cc4dce2f0dc1b8",
  "c20a045492eff5a7929f4c6570a57137ef5544906a42595a9b6ebe4392687538",
  "86bd7dac700c7eb8344897ad6b77afa7a103f5398f66a168320964f03eeff1bf",
  "ffc12a6a00b6ed86720436afa04e4b112f50c3cc1b64e81fbe01e2d61b592689",
  "1e6ee5fe80f02a9c674b236a466bfc4225cebfb1d54b62eee9b0d02d70d51e49",
  "c7a110342adff5d5d7bc3a838d50aa2f3d3a6bff9b94aefa6a04a18e30746102",
  "d46b8e290e8c7333f57cb6e9135f2779bf11e2cde41525bd6191a8445840ad7d",
  "189fef0e79a057b3c0eb47915d2281b5e72b986c4dcad19dbae089942c262e09",
  "d6996f8833d122b4b0894c2defadd83371db0ce1a653fb4ce05857422e5c1ddc",
  "3fda83347a6c407823c84fc66cd64088df4fb3cec5549cdfad3d7252ef452dde",
  "7c13babaeca9241673a73e347aaac325a9733f27b2a5ef296de6eba67af24143",
  "79510a524fdcd636c0b06f41254c80a75e6e025b5ffd50177135d6e379d5af98",
  "6f00098d75c8cae88ba06586587aa3f0e5ca61fd7bafee6ffa57b7f448ab159a",
  "f6fa4c60c9807440ce4d7e1900a1146b4a968e88060826e8ec52e13ceb078531",
  "f8a09f954ff569743bf6d49b040af994c3d1cc04becb11dd2d0fc382fadef51b",
  "91cebc5a5a2c97cd1b7a8a8ff236f5e92f023d5b83813b74ff05b44ba060e5be",
  "5a2f6b38f15a89036e926999103f344d7e932f5be1728c40bf7e3534fe02a58c",
  "07b42eed01f602f9d35166eccf570669f368f0690700e3307fe312b011b1e04b",
  "0ff19fb8e3116e9d9c2daeea8c7bb3bb504a02aa8b2a0a1d41641353ae2ed97e",
  "2b3920537388c6b16bb7412fdcdb5a3b11ab1d270a97d0feb2a446955d5f1b63",
  "96c1f5cb65e53eaa29f8cb399eb631a4e2b868eb6bd98ffc42904d129119641a",
  "bae6feaef4fd722cc15cb59b561262e8971bc4145b48b6ee7b10328fdc4454a0",
  "bc2abbaa97379466f8bdd2d10c42fb3f3631459496ec9c588b8ca50f2ebef922",
  "62ef27a98876dba75a87b1719cc9b718d62f5200d9f9d6753e644d0ea79bec2b",
  "4f4be2183c9e00f86cb31400c4660c49ef446d2c57639837bd28d91347e84791",
  "23bb1f3c8a402b26eab46632600ed4a835bf424f79d800c681b9af17cab623bc",
  "794b1d19587307e3efffbebcf108feb137a77a883ca4a677c4c1072c276af88b",
  "1e5adf9fbcf19691e14b3783b3da2098eb329c781b81825784e95ddaed196fb5",
  "12d5de11d917dd379b3b4694a977708eeb85e933940dc992da8e71e067a3fe3c",
  "b3b639032b9a19e5a9fff6d933fecceca7bee952d4b92a6c3abe048d6b1eae02",
  "a8f2997a1809cc0a5c6716776515a37f54e10806139c2afe589a359f6303cf88",
  "020b9b2dc115bc29ab130f6f515e9c3f78cdf5d7671be5e9281df6fbecc07324",
  "3c5bb7edd20ce6034ac6c7b5c0c586a2ddba940daf72ca3be7008be770251a33",
  "cdb6e37f495ec5c050cad8dad3b546dec3e73c6fa7857a3358e90510dbcd895d"
];
// Neither spelling nor CIK continuity proves equivalence of upstream documents.
// Preserve both observations. Any change beyond the exact two named metadata
// pairs and retrieval fields stops replay, even on a quarantined issuer.
const namePairs={
  "0000002809":["AGNICO EAGLE MINES LIMITED","AGNICO EAGLE MINES LTD"],
  "0001389170":["TARGA RESOURCES CORP.","Targa Resources Corp."]
};
export function metadata(io,cik,x,y){
  const names=namePairs[cik];
  if(names)ok(x.entity_name===names[0] && y.entity_name===names[1] &&
    x.source_sha256!==y.source_sha256,"entity name");
  const expected={...x,retrieved_at:y.retrieved_at,source_sha256:y.source_sha256};
  if(names)expected.entity_name=names[1];
  ok(JSON.stringify(expected)===JSON.stringify(y),"fact drift");
  return names?{entity_names:names.slice(),fields_sha256:io.sha(JSON.stringify(y.fields)),
    fact_count:Object.values(y.fields).reduce((n,f)=>n+f.length,0),raw_equivalence:null}:null;
}
export function vintages(io,readOld){
  const changes=facts.map(([cik,current,packed,decoded,rank,old],i)=>{
    const file="CapitalSignal/data/fundamentals/companyfacts/"+cik+".json.gz";
    const a=readOld(file),b=io.read(file);
    ok(io.sha(a)===priorPacked[i] && io.sha(b)===packed && old!==current &&
      b.length-a.length===scope.byte_deltas[i],"vintage bytes");
    const x=JSON.parse(io.unpack(a)),y=JSON.parse(io.unpack(b));
    ok(x.cik===cik && y.cik===cik && Date.parse(x.retrieved_at)<Date.parse(y.retrieved_at) &&
      [x,y].every(z=>/^[a-f0-9]{64}$/.test(z.source_sha256)),"vintage source");
    const changed=x.source_sha256!==y.source_sha256;
    ok(changed===digestHolds.includes(cik),"upstream status");
    const identity=metadata(io,cik,x,y);
    return {rank,cik,identity,old,current,prior_packed:priorPacked[i],packed,decoded,delta:b.length-a.length,
      retrieved:[x.retrieved_at,y.retrieved_at],upstream:[x.source_sha256,y.source_sha256],
      status:changed?"upstream_digest_review":"retrieval_only",admitted:0};
  });
  return {revision,previous:"4230b703c6dd5e18a73adee7acf3ed3c94a9ca52",version,changes,approved:false,admitted:0};
}


